"""Agent 2: collects the problem, landmark and time slot, and answers questions."""
from langgraph.types import interrupt

from app.llm import understand_reply
from app.messages import slot_list, text
from app.models import SLOTS, CallState, CustomerReply
from app.rag import answer_question
from app.safety import asks_not_to_be_called, mentions_danger

MAX_UNCLEAR = 2


def missing_detail(state: CallState) -> str | None:
    """The next thing to ask for. Rescheduling customers are asked for a time first."""
    order = ["problem", "landmark", "slot"]
    if state["status"] == "reschedule_pending":
        order = ["slot", "problem", "landmark"]
    return next((name for name in order if not state.get(name)), None)


def available_slots(state: CallState) -> list[str]:
    """Open slots, plus the customer's own booking unless they gave it up."""
    slots = set(state["open_slots"])
    if state["booked_slot_released"]:
        slots.discard(state["booked_slot"])
    else:
        slots.add(state["booked_slot"])
    return sorted(slots)


def ask_details(state: CallState) -> dict:
    """Add the next question to what the agent is about to say, or finish."""
    language = state["language"]
    missing = missing_detail(state)
    if missing is None:
        done = text("done", language, slot=SLOTS[state["slot"]])
        return {"say": f"{state['say']} {done}".strip(), "next": "end_call"}
    question = text(f"ask_{missing}", language, appliance=state["appliance"],
                    slots=slot_list(available_slots(state), language))
    return {"say": f"{state['say']} {question}".strip(), "next": "listen_for_details"}


def listen_for_details(state: CallState) -> dict:
    """Say the question and pause until the customer replies."""
    heard = interrupt({"visit_id": state["visit_id"], "say": state["say"],
                       "asked": missing_detail(state)}).strip()
    return {
        "heard": heard,
        "transcript": [
            {"speaker": "agent", "text": state["say"]},
            {"speaker": "customer", "text": heard or "(silence)"},
        ],
        "say": "",
    }


def understand(state: CallState) -> dict:
    """Turn the reply into JSON with the model."""
    heard, language = state["heard"], state["language"]

    # Safety and do-not-call come first and work even if the model is down.
    if mentions_danger(heard):
        return _danger(heard, language)
    if asks_not_to_be_called(heard):
        return _do_not_call(language)
    if not heard:
        return _unclear(state, text("unclear", language))

    try:
        reply = understand_reply(heard, missing_detail(state),
                                 state["transcript"][-2]["text"], state["booked_slot"])
    except Exception as error:  # any model or network fault: a person takes over
        return _to_human(f"AI model failed ({type(error).__name__})", language)
    return {"reply": reply.model_dump(), "extracted": [reply.model_dump()],
            "next": "apply_rules"}


def apply_rules(state: CallState) -> dict:
    """Decide what the understood reply changes. Plain rules, no AI."""
    reply = CustomerReply(**state["reply"])
    heard, language = state["heard"], reply.language
    asked = missing_detail(state)

    if reply.danger:
        return _danger(reply.appliance_problem or heard, language)
    if reply.intent == "do_not_call":
        return _do_not_call(language)
    if reply.intent == "cancel":
        return {"language": language, "status": "cancelled", "slot": None,
                "booked_slot_released": True, "say": text("cancelled", language),
                "next": "end_call"}

    update: dict = {"language": language, "say": "", "next": "ask_details"}
    if reply.appliance_problem:
        update["problem"] = reply.appliance_problem
    if reply.landmark:
        update["landmark"] = reply.landmark

    if reply.intent == "other_day":
        return update | {"status": "reschedule_pending", "slot": None,
                         "booked_slot_released": True, "say": text("human", language),
                         "human_reasons": ["Wants a visit on another day"],
                         "next": "human_handoff"}
    if reply.intent == "not_home":
        update |= {"status": "reschedule_pending", "slot": None, "booked_slot_released": True,
                   "say": text("not_home", language)}

    now = {**state, **update}
    if reply.possible_slots:
        slot_update = _choose_slot(now, reply.possible_slots)
        if "slot" not in slot_update:
            return update | slot_update  # full or vague: offer choices or hand over
        update |= slot_update

    if reply.question:
        return update | {"question": reply.question, "next": "answer_faq"}

    learned = asked is not None and bool({**state, **update}.get(asked))
    if learned or reply.intent == "not_home":
        return update | {"unclear_replies": 0}
    return update | _unclear(now, text("unclear", language))


def answer_faq(state: CallState) -> dict:
    """Answer from the FAQ and price list, or say we do not know and flag a human."""
    language = state["language"]
    try:
        result = answer_question(state["question"], language)
    except Exception as error:
        return {"question": None, "say": text("faq_unknown", language),
                "human_reasons": [f"FAQ lookup failed ({type(error).__name__}): "
                                  f"{state['question']}"]}
    if result.found:
        return {"question": None, "say": result.answer}
    return {"question": None, "say": text("faq_unknown", language),
            "human_reasons": [f"Question not in FAQ: {state['question']}"]}


def _choose_slot(state: CallState, wanted: list[str]) -> dict:
    """Book one clear, free slot. Otherwise offer the closest choices."""
    free = available_slots(state)
    matches = [slot for slot in wanted if slot in free]
    language = state["language"]

    if len(wanted) == 1 and matches:
        slot = matches[0]
        moved = slot != state["booked_slot"]
        return {"slot": slot, "status": "rescheduled" if moved else "confirmed",
                "booked_slot_released": moved}

    intro = state["say"]
    if not matches:
        full = text("slot_full", language, slot=slot_list(wanted, language))
        intro = f"{intro} {full}".strip()
    offer = text("ask_slot", language, slots=slot_list(matches or free, language))
    return _unclear(state, intro, offer)


def _unclear(state: CallState, intro: str, question: str | None = None) -> dict:
    """Ask once more; hand over if the customer is still unclear."""
    count = state["unclear_replies"] + 1
    if count >= MAX_UNCLEAR:
        reason = f"Unclear reply about {missing_detail(state)}: {state['heard'] or 'silence'}"
        return _to_human(reason, state["language"]) | {"unclear_replies": count}
    if question:
        return {"unclear_replies": count, "say": f"{intro} {question}".strip(),
                "next": "listen_for_details"}
    return {"unclear_replies": count, "say": intro, "next": "ask_details"}


def _danger(problem: str, language: str) -> dict:
    return {"language": language, "urgent": True, "problem": problem,
            "say": text("danger", language), "human_reasons": ["Safety risk reported"],
            "next": "human_handoff"}


def _do_not_call(language: str) -> dict:
    return {"language": language, "do_not_call": True, "say": text("do_not_call", language),
            "human_reasons": ["Asked not to be called; decide what to do with the visit"],
            "next": "human_handoff"}


def _to_human(reason: str, language: str) -> dict:
    return {"language": language, "say": text("human", language), "human_reasons": [reason],
            "next": "human_handoff"}
