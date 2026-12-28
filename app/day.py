"""The full day as one LangGraph: call every customer, then plan the technicians."""
import operator
from collections.abc import Callable
from datetime import date
from typing import Annotated, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from app.db import Store
from app.decision import build_schedule
from app.graph import build_call_graph, new_call
from app.models import Decision
from app.simulator import call_result


class DayState(TypedDict, total=False):
    visit_date: str
    to_call: list[str]
    visit: dict  # the visit being called now
    results: Annotated[list[dict], operator.add]
    decisions: list[Decision]


def build_day_graph(store: Store, on_call_end: Callable[[dict], None]):
    call_graph = build_call_graph()  # agents 1 and 2

    def start_day(state: DayState) -> dict:
        return {"to_call": store.visits_to_call(date.fromisoformat(state["visit_date"]))}

    def next_customer(state: DayState) -> dict:
        """Load the next visit with the slots that are open right now."""
        return {"visit": store.load_visit(state["to_call"][0]), "to_call": state["to_call"][1:]}

    def call_customer(state: DayState) -> dict:
        """Run one whole call. It pauses each time the customer has to reply."""
        return {"results": [call_result(call_graph.invoke(new_call(state["visit"])))]}

    def save_call(state: DayState) -> dict:
        store.save_call(state["results"][-1])
        on_call_end(state["results"][-1])
        return {}

    def decide(state: DayState) -> dict:
        """Agent 3."""
        planning = store.planning_data(date.fromisoformat(state["visit_date"]))
        calls = {result["visit_id"]: result for result in state["results"]}
        return {"decisions": build_schedule(*planning, calls)}

    def save_schedule(state: DayState) -> dict:
        store.save_schedule(date.fromisoformat(state["visit_date"]), state["decisions"])
        return {}

    def more_calls(state: DayState) -> str:
        return "next_customer" if state["to_call"] else "decide"

    graph = StateGraph(DayState)
    for node in (start_day, next_customer, call_customer, save_call, decide, save_schedule):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "start_day")
    graph.add_conditional_edges("start_day", more_calls, ["next_customer", "decide"])
    graph.add_edge("next_customer", "call_customer")
    graph.add_edge("call_customer", "save_call")
    graph.add_conditional_edges("save_call", more_calls, ["next_customer", "decide"])
    graph.add_edge("decide", "save_schedule")
    graph.add_edge("save_schedule", END)
    return graph.compile(checkpointer=InMemorySaver())
