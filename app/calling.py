"""Agent 1: rings the customer, plays the menu and handles the key press."""
from langgraph.types import interrupt

from app.messages import text
from app.models import CallState
from app.safety import asks_not_to_be_called, mentions_danger

MAX_TRIES = 2


def place_call(state: CallState) -> dict:
    """Prepare the opening menu."""
    menu = text("menu", name=state["customer_name"], appliance=state["appliance"])
    return {"say": menu}


def listen_for_key(state: CallState) -> dict:
    """Say the menu and pause until the customer presses a key."""
    heard = interrupt({"visit_id": state["visit_id"], "say": state["say"],
                       "asked": "key"}).strip()
    return {
        "heard": heard,
        "transcript": [
            {"speaker": "agent", "text": state["say"]},
            {"speaker": "customer", "text": heard or "(no answer)"},
        ],
    }


def handle_key(state: CallState) -> dict:
    """Decide what the key press means. Plain rules, no AI."""
    key = state["heard"]

    if key == "1":
        return {"responses": ["confirm"], "status": "confirmed", "say": text("confirmed"),
                "next": "ask_details"}
    if key == "2":
        return {"responses": ["cancel"], "status": "cancelled", "booked_slot_released": True,
                "say": text("cancelled"), "next": "end_call"}
    if key == "3":
        return {"responses": ["reschedule"], "status": "reschedule_pending",
                "say": text("reschedule"), "next": "ask_details"}

    if key == "":
        missed = state["missed_calls"] + 1
        update = {"responses": ["no_answer"], "missed_calls": missed}
        if missed < MAX_TRIES:
            return update | {"next": "place_call"}
        return update | {"status": "no_answer", "say": text("no_answer"),
                         "human_reasons": [f"No answer after {missed} calls"],
                         "next": "human_handoff"}

    # The customer spoke instead of pressing a key.
    if mentions_danger(key):
        return {"responses": ["spoke"], "urgent": True, "problem": key, "say": text("danger"),
                "human_reasons": ["Safety risk reported"], "next": "human_handoff"}
    if asks_not_to_be_called(key):
        return {"responses": ["do_not_call"], "do_not_call": True, "say": text("do_not_call"),
                "human_reasons": ["Asked not to be called; decide what to do with the visit"],
                "next": "human_handoff"}

    wrong = state["wrong_keys"] + 1
    update = {"responses": [f"wrong_key:{key}"], "wrong_keys": wrong}
    if wrong < MAX_TRIES:
        menu = text("menu", name=state["customer_name"], appliance=state["appliance"])
        return update | {"say": f"{text('wrong_key')} {menu}", "next": "listen_for_key"}
    return update | {"say": text("wrong_key_end"),
                     "human_reasons": [f"{wrong} wrong key presses"], "next": "human_handoff"}
