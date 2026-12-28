"""Plays the phone line: passes text between a graph and a simulated customer."""
from collections.abc import Callable
from datetime import date
from uuid import uuid4

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from langsmith import traceable

from app.graph import build_call_graph, new_call

RESULT_FIELDS = ["visit_id", "customer_name", "status", "booked_slot", "slot",
                 "booked_slot_released", "problem", "landmark", "language", "urgent",
                 "do_not_call", "human_reasons", "responses", "extracted", "transcript"]

# A customer gets {"visit_id", "say", "asked"} and returns the reply. "" means silence.
Customer = Callable[[dict], str]


def call_result(state: dict) -> dict:
    """The parts of a finished call worth keeping."""
    result = {field: state[field] for field in RESULT_FIELDS}
    result["needs_human"] = bool(state["human_reasons"])
    return result


def _run(graph, start: dict, customer: Customer) -> dict:
    """Run a graph, resuming it with a reply each time it pauses."""
    config = {"configurable": {"thread_id": str(uuid4())}, "recursion_limit": 200}
    state = graph.invoke(start, config)
    while "__interrupt__" in state:
        reply = customer(state["__interrupt__"][0].value)
        state = graph.invoke(Command(resume=reply), config)
    return state


# traceable groups every step of a run into one LangSmith trace.
@traceable(name="customer call", process_inputs=lambda inputs: {"visit": inputs["visit"]})
def run_call(visit: dict, customer: Customer) -> dict:
    return call_result(_run(build_call_graph(InMemorySaver()), new_call(visit), customer))


@traceable(name="full day", process_inputs=lambda inputs: {"date": str(inputs["visit_date"])})
def run_day(store, visit_date: date, customer: Customer,
            on_call_end: Callable[[dict], None] = lambda result: None) -> dict:
    from app.day import build_day_graph

    graph = build_day_graph(store, on_call_end)
    state = _run(graph, {"visit_date": visit_date.isoformat(), "results": []}, customer)
    return {"results": state["results"], "decisions": state["decisions"]}


class ScriptedCustomers:
    """Mock customers from day.json. Each reply is matched to what the agent asked for."""

    def __init__(self, visits: list[dict]) -> None:
        self.replies = {v["id"]: {asked: iter(r) for asked, r in v["replies"].items()}
                        for v in visits}

    def __call__(self, turn: dict) -> str:
        return next(self.replies[turn["visit_id"]].get(turn["asked"], iter(())), "")
