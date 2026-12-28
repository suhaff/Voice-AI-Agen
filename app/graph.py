"""Connects the agents for one customer call with LangGraph."""
from langgraph.graph import END, START, StateGraph

from app import calling, detail
from app.models import CallState


def human_handoff(state: CallState) -> dict:
    """Mark the case for a person. It joins the human queue in MongoDB when it is saved."""
    return {"next": "end_call"}


def end_call(state: CallState) -> dict:
    """Record the agent's last words."""
    return {"transcript": [{"speaker": "agent", "text": state["say"]}]}


def go_next(state: CallState) -> str:
    return state["next"]


def build_call_graph(checkpointer=None):
    """The checkpointer remembers the call while it waits for the customer.

    Inside the full day there is none here, because the day graph lends its own.
    """
    graph = StateGraph(CallState)
    # Agent 1
    graph.add_node("place_call", calling.place_call)
    graph.add_node("listen_for_key", calling.listen_for_key)
    graph.add_node("handle_key", calling.handle_key)
    # Agent 2
    graph.add_node("ask_details", detail.ask_details)
    graph.add_node("listen_for_details", detail.listen_for_details)
    graph.add_node("understand", detail.understand)
    graph.add_node("apply_rules", detail.apply_rules)
    graph.add_node("answer_faq", detail.answer_faq)
    # Endings
    graph.add_node("human_handoff", human_handoff)
    graph.add_node("end_call", end_call)

    graph.add_edge(START, "place_call")
    graph.add_edge("place_call", "listen_for_key")
    graph.add_edge("listen_for_key", "handle_key")
    graph.add_conditional_edges("handle_key", go_next, [
        "place_call", "listen_for_key", "ask_details", "human_handoff", "end_call"])
    graph.add_conditional_edges("ask_details", go_next, ["listen_for_details", "end_call"])
    graph.add_edge("listen_for_details", "understand")
    graph.add_conditional_edges("understand", go_next, [
        "apply_rules", "ask_details", "human_handoff"])
    graph.add_conditional_edges("apply_rules", go_next, [
        "ask_details", "listen_for_details", "answer_faq", "human_handoff", "end_call"])
    graph.add_edge("answer_faq", "ask_details")
    graph.add_edge("human_handoff", "end_call")
    graph.add_edge("end_call", END)
    return graph.compile(checkpointer=checkpointer)


def new_call(visit: dict) -> dict:
    """Starting state for one visit."""
    return {
        **visit, "language": "en", "say": "", "heard": "", "question": None,
        "transcript": [], "reply": None, "extracted": [],
        "responses": [], "human_reasons": [], "status": "pending",
        "missed_calls": 0, "wrong_keys": 0, "unclear_replies": 0,
        "problem": None, "landmark": None, "slot": None,
        "booked_slot_released": False, "urgent": False, "do_not_call": False,
    }
