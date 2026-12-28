"""The full day on a real local PostgreSQL. The AI model is the offline stand-in."""
from datetime import date

import pytest
from psycopg.errors import CheckViolation, UniqueViolation
from pymongo.errors import ServerSelectionTimeoutError

from app.db import load_day, open_store
from app.simulator import ScriptedCustomers, run_day

TOMORROW = date(2026, 12, 29)


@pytest.fixture(scope="module")
def store():
    with open_store(offline=True, local_name="tests") as store:
        yield store


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("OFFLINE", "1")
    monkeypatch.setenv("LANGSMITH_TRACING", "false")


@pytest.fixture
def fresh(store):
    store.reset(load_day(), TOMORROW)
    return store


def play(store):
    return run_day(store, TOMORROW, ScriptedCustomers(load_day()["visits"]))


def test_full_day(fresh):
    outcome = play(fresh)
    actions = {d["case_id"]: (d["action"], d["slot"]) for d in outcome["decisions"]}
    assert actions == {
        "V001": ("schedule", "09-11"),
        "V002": ("schedule", "09-11"),
        "V003": ("human", "09-11"),      # no answer: slot held
        "V004": ("schedule", "14-16"),   # moved after "I will not be home"
        "V005": ("schedule", "16-18"),   # moved after a vague time
        "V006": ("schedule", "11-13"),   # 9 AM was full, kept own slot
        "V007": ("human", "14-16"),      # burning smell: slot held
        "V008": ("schedule", "14-16"),   # confirmed, cost question passed on
        "V009": ("human", "16-18"),      # do not call: slot held
        "V010": ("cancelled", None),
        "W001": ("schedule", "11-13"),
        "W002": ("wait", None),
        "W003": ("schedule", "16-18"),
        "W004": ("schedule", "11-13"),
    }
    rows = fresh.schedule()
    assert len(rows) == 9
    assert len({(r["technician"], r["slot"]) for r in rows}) == 9

    human = fresh.human_cases()
    assert [c["case_id"] for c in human] == ["V007", "V003", "V008", "V009"]

    responses = fresh.pg.execute("SELECT response FROM repair.call_responses "
                                 "WHERE visit_id IN ('V002', 'V003') ORDER BY id").fetchall()
    assert [r["response"] for r in responses] == [
        "wrong_key:7", "confirm", "no_answer", "no_answer"]

    saved = fresh.mongo.calls.find_one({"visit_id": "V002"})
    assert saved["transcript"] and saved["extracted"][0]["language"] == "hi"


def test_do_not_call_is_respected_next_time(fresh):
    play(fresh)
    fresh.pg.execute("UPDATE repair.visits SET status = 'pending'")
    assert "V009" not in fresh.visits_to_call(TOMORROW)


@pytest.mark.parametrize("statement", [
    "UPDATE repair.visits SET technician_id = 'T1' WHERE id = 'V002'",
    "INSERT INTO repair.schedule (visit_date, slot, technician_id, visit_id, reason) VALUES "
    "('2026-12-29', '09-11', 'T1', 'V001', 'a'), ('2026-12-29', '09-11', 'T1', 'V002', 'b')",
])
def test_database_refuses_double_booking(fresh, statement):
    with pytest.raises(UniqueViolation):
        fresh.pg.execute(statement)


def test_move_to_a_full_slot_changes_nothing(fresh):
    result = {"visit_id": "V010", "responses": ["reschedule"], "status": "rescheduled",
              "problem": None, "landmark": None, "booked_slot_released": True, "slot": "09-11",
              "do_not_call": False}
    with pytest.raises(CheckViolation):  # no free technician
        fresh.save_call(result)
    row = fresh.pg.execute("SELECT slot, status FROM repair.visits WHERE id = 'V010'").fetchone()
    assert (row["slot"], row["status"]) == ("16-18", "pending")


def test_bookings_survive_when_mongodb_is_down(fresh, monkeypatch):
    def down(*args, **kwargs):
        raise ServerSelectionTimeoutError("down")
    monkeypatch.setattr(fresh.mongo.calls, "insert_many", down)
    monkeypatch.setattr(fresh.mongo.decisions, "insert_many", down)
    play(fresh)
    assert len(fresh.schedule()) == 9
