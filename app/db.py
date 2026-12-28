"""Storage. PostgreSQL holds bookings, MongoDB holds transcripts and decision logs."""
import json
import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from pymongo import MongoClient
from pymongo.errors import PyMongoError

from app.models import SLOTS, Decision

ROOT = Path(__file__).parent.parent
log = logging.getLogger(__name__)


class Store:
    def __init__(self, postgres: psycopg.Connection, mongo_db) -> None:
        self.pg = postgres
        self.mongo = mongo_db

    # --- mock data ---------------------------------------------------------

    def reset(self, day: dict, visit_date: date) -> None:
        """Wipe our own tables and collections, then load the mock day."""
        phone = 1
        with self.pg.transaction():
            self.pg.execute((ROOT / "sql" / "schema.sql").read_text(encoding="utf-8"))
            for tech in day["technicians"]:
                self.pg.execute("INSERT INTO repair.technicians VALUES (%s, %s)",
                                (tech["id"], tech["name"]))
            for case in day["visits"] + day["waiting_list"]:
                self.pg.execute(
                    "INSERT INTO repair.customers (id, name, phone) VALUES (%s, %s, %s)",
                    (f"C-{case['id']}", case["name"], f"+91-00000-{phone:05d}"))
                phone += 1
            for visit in day["visits"]:
                self.pg.execute(
                    "INSERT INTO repair.visits (id, customer_id, appliance, visit_date, "
                    "booked_slot, slot, technician_id) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (visit["id"], f"C-{visit['id']}", visit["appliance"], visit_date,
                     visit["slot"], visit["slot"], visit["technician"]))
            for person in day["waiting_list"]:
                since = visit_date - timedelta(days=person["days_waiting"])
                self.pg.execute(
                    "INSERT INTO repair.waiting_list VALUES (%s, %s, %s, %s, %s)",
                    (person["id"], f"C-{person['id']}", person["appliance"],
                     person["preferred_slots"], since))
        self.mongo.calls.delete_many({})
        self.mongo.decisions.delete_many({})

    # --- reading -----------------------------------------------------------

    def visits_to_call(self, visit_date: date) -> list[str]:
        """Visits not called yet, leaving out customers who asked us not to call."""
        rows = self.pg.execute(
            "SELECT v.id FROM repair.visits v JOIN repair.customers c ON c.id = v.customer_id "
            "WHERE v.visit_date = %s AND v.status = 'pending' AND NOT c.do_not_call "
            "ORDER BY v.id", (visit_date,))
        return [row["id"] for row in rows]

    def load_visit(self, visit_id: str) -> dict:
        """One visit in the shape a call needs, with the slots open right now."""
        visit = self.pg.execute(
            "SELECT v.id AS visit_id, c.name AS customer_name, v.appliance, v.booked_slot, "
            "v.visit_date FROM repair.visits v JOIN repair.customers c ON c.id = v.customer_id "
            "WHERE v.id = %s", (visit_id,)).fetchone()
        visit["open_slots"] = self._open_slots(visit.pop("visit_date"))
        return visit

    def _open_slots(self, visit_date: date) -> list[str]:
        """Slots where at least one technician is free."""
        technicians = self.pg.execute(
            "SELECT count(*) AS n FROM repair.technicians").fetchone()["n"]
        rows = self.pg.execute(
            "SELECT slot, count(*) AS n FROM repair.visits "
            "WHERE visit_date = %s AND slot IS NOT NULL GROUP BY slot", (visit_date,))
        taken = {row["slot"]: row["n"] for row in rows}
        return [slot for slot in SLOTS if taken.get(slot, 0) < technicians]

    def planning_data(self, visit_date: date) -> tuple[list[dict], list[dict], list[dict]]:
        """Visits, waiting list (longest wait first) and technicians."""
        visits = self.pg.execute(
            "SELECT v.*, c.name AS customer_name, c.do_not_call FROM repair.visits v "
            "JOIN repair.customers c ON c.id = v.customer_id "
            "WHERE v.visit_date = %s ORDER BY v.id", (visit_date,)).fetchall()
        waiting = self.pg.execute(
            "SELECT w.*, c.name AS customer_name FROM repair.waiting_list w "
            "JOIN repair.customers c ON c.id = w.customer_id "
            "WHERE NOT c.do_not_call ORDER BY w.waiting_since, w.id").fetchall()
        technicians = self.pg.execute(
            "SELECT * FROM repair.technicians ORDER BY id").fetchall()
        return visits, waiting, technicians

    def schedule(self) -> list[dict]:
        query = (ROOT / "sql" / "schedule_query.sql").read_text(encoding="utf-8")
        return self.pg.execute(query).fetchall()

    def human_cases(self) -> list[dict]:
        """The MongoDB query for cases sent to a human, urgent ones first."""
        return list(self.mongo.decisions.find({"needs_human": True}, {"_id": 0})
                    .sort([("urgent", -1), ("case_id", 1)]))

    # --- writing -----------------------------------------------------------

    def save_call(self, result: dict) -> None:
        """Save one finished call. The booking changes happen together or not at all."""
        visit_id = result["visit_id"]
        with self.pg.transaction():
            for response in result["responses"]:
                self.pg.execute(
                    "INSERT INTO repair.call_responses (visit_id, response) VALUES (%s, %s)",
                    (visit_id, response))
            self.pg.execute(
                "UPDATE repair.visits SET status = %s, problem = %s, landmark = %s WHERE id = %s",
                (result["status"], result["problem"], result["landmark"], visit_id))
            if result["booked_slot_released"]:
                self._move_visit(visit_id, result["slot"])
            if result["do_not_call"]:
                self.pg.execute(
                    "UPDATE repair.customers SET do_not_call = TRUE WHERE id = "
                    "(SELECT customer_id FROM repair.visits WHERE id = %s)", (visit_id,))
        self._log(self.mongo.calls, [result])

    def _move_visit(self, visit_id: str, slot: str | None) -> None:
        """Give up the old slot and, if there is a new one, take a free technician in it."""
        self.pg.execute("UPDATE repair.visits SET slot = NULL, technician_id = NULL "
                        "WHERE id = %s", (visit_id,))
        if slot:
            self.pg.execute(
                "UPDATE repair.visits v SET slot = %(slot)s, technician_id = ("
                "  SELECT t.id FROM repair.technicians t WHERE NOT EXISTS ("
                "    SELECT 1 FROM repair.visits o WHERE o.technician_id = t.id"
                "    AND o.visit_date = v.visit_date AND o.slot = %(slot)s)"
                "  ORDER BY t.id LIMIT 1) WHERE v.id = %(id)s",
                {"slot": slot, "id": visit_id})

    def save_schedule(self, visit_date: date, decisions: list[Decision]) -> None:
        """Replace the plan for this date and log every decision."""
        with self.pg.transaction():
            self.pg.execute("DELETE FROM repair.schedule WHERE visit_date = %s", (visit_date,))
            for d in decisions:
                if d["action"] != "schedule":
                    continue
                column = "waiting_id" if d["from_waiting_list"] else "visit_id"
                self.pg.execute(
                    f"INSERT INTO repair.schedule (visit_date, slot, technician_id, {column}, "
                    "reason) VALUES (%s, %s, %s, %s, %s)",
                    (visit_date, d["slot"], d["technician_id"], d["case_id"], d["reason"]))
        self._log(self.mongo.decisions,
                  [{**d, "visit_date": visit_date.isoformat()} for d in decisions])

    def _log(self, collection, documents: list[dict]) -> None:
        """MongoDB is a log: if it is down, warn and keep the bookings safe in PostgreSQL."""
        now = datetime.now(UTC)
        try:
            collection.insert_many([{**doc, "saved_at": now} for doc in documents])
        except PyMongoError as error:
            log.warning("MongoDB save failed (%s); bookings are still saved",
                        type(error).__name__)


@contextmanager
def open_store(offline: bool, local_name: str = "day") -> Iterator[Store]:
    """Cloud databases from .env, or local ones in offline mode."""
    if offline:
        with _local_databases(local_name) as (postgres_url, mongo):
            with _connect(postgres_url) as postgres:
                yield Store(postgres, mongo.voice_ai_agent)
        return
    with (_connect(os.environ["POSTGRES_URL"]) as postgres,
          MongoClient(os.environ["MONGODB_URL"], serverSelectionTimeoutMS=8000) as mongo):
        mongo.admin.command("ping")  # fail now with a clear error, not halfway through the day
        yield Store(postgres, mongo.voice_ai_agent)


def _connect(url: str) -> psycopg.Connection:
    # prepare_threshold=None keeps this working behind Neon's connection pooler.
    return psycopg.connect(url, autocommit=True, row_factory=dict_row, prepare_threshold=None,
                           connect_timeout=15)


@contextmanager
def _local_databases(name: str):
    """A real PostgreSQL in the temp folder and an in-memory imitation of MongoDB.

    The folder is reused, because creating it is slow. The first run takes the longest.
    """
    import tempfile

    import mongomock
    import pgserver

    folder = Path(tempfile.gettempdir()) / f"voice-agent-postgres-{name}"
    server = pgserver.get_server(folder, cleanup_mode="stop")
    try:
        yield server.get_uri(), mongomock.MongoClient()
    finally:
        server.cleanup()


def load_day() -> dict:
    return json.loads((ROOT / "data" / "day.json").read_text(encoding="utf-8"))
