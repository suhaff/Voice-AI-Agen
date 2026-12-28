"""Plays the phone line: passes text between the graph and a customer."""
from collections.abc import Callable
from uuid import uuid4

from langgraph.types import Command

from app.graph import build_call_graph, new_call

RESULT_FIELDS = ["visit_id", "customer_name", "status", "booked_slot", "slot",
                 "booked_slot_released", "problem", "landmark", "language", "urgent",
                 "do_not_call", "human_reasons", "responses", "transcript"]


def run_call(visit: dict, customer: Callable[[str], str]) -> dict:
    """Run one call. `customer` gets what the agent says and returns the reply."""
    graph = build_call_graph()
    config = {"configurable": {"thread_id": str(uuid4())}, "run_name": f"call {visit['visit_id']}"}
    state = graph.invoke(new_call(visit), config)
    while "__interrupt__" in state:
        reply = customer(state["__interrupt__"][0].value)
        state = graph.invoke(Command(resume=reply), config)
    result = {field: state[field] for field in RESULT_FIELDS}
    result["needs_human"] = bool(state["human_reasons"])
    return result
