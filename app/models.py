"""Shared data shapes: time slots, the customer's reply as JSON, and the call state."""
import operator
from typing import Annotated, Literal, TypedDict

from pydantic import BaseModel, Field

SlotId = Literal["09-11", "11-13", "14-16", "16-18"]
SLOTS: dict[str, str] = {
    "09-11": "9 to 11 AM",
    "11-13": "11 AM to 1 PM",
    "14-16": "2 to 4 PM",
    "16-18": "4 to 6 PM",
}


class CustomerReply(BaseModel):
    """What one spoken reply means. The model fills this in; it makes no decisions."""

    language: Literal["en", "hi"] = Field(
        description="hi for Hindi, including Hindi typed in English letters"
    )
    intent: Literal["details", "not_home", "cancel", "other_day", "do_not_call"] = Field(
        description="not_home: will not be home at the booked time. other_day: wants a day "
        "other than tomorrow. do_not_call: wants no more calls. Otherwise details."
    )
    appliance_problem: str | None = Field(description="Fault described, in English, or null")
    landmark: str | None = Field(description="Address landmark mentioned, or null")
    possible_slots: list[SlotId] = Field(
        description="Every visit slot that fits the time they asked for. One if clear, "
        "several if vague, empty if they gave no preferred visit time."
    )
    question: str | None = Field(description="Question the customer asked us, or null")
    danger: str | None = Field(
        description="Safety risk such as burning smell, smoke, sparks, shock or gas, or null"
    )


class FaqAnswer(BaseModel):
    """An answer based only on the FAQ and price list."""

    found: bool = Field(description="True only if the notes directly answer the question")
    answer: str = Field(description="Short answer in the requested language, empty if not found")


class CallState(TypedDict, total=False):
    # The visit being confirmed
    visit_id: str
    customer_name: str
    appliance: str
    booked_slot: str
    open_slots: list[str]
    # The conversation
    language: str
    say: str  # what the agent says next
    heard: str  # what the customer just said or pressed
    question: str | None  # question waiting for the FAQ lookup
    transcript: Annotated[list[dict], operator.add]
    reply: dict | None  # the latest reply as JSON
    extracted: Annotated[list[dict], operator.add]  # every reply as JSON
    next: str  # which node runs next
    # Counters, so no loop can run for ever
    missed_calls: int
    wrong_keys: int
    unclear_replies: int
    # Results
    responses: Annotated[list[str], operator.add]  # every menu response, in order
    status: str  # pending, confirmed, reschedule_pending, rescheduled, cancelled, no_answer
    problem: str | None
    landmark: str | None
    slot: str | None
    booked_slot_released: bool
    urgent: bool
    do_not_call: bool
    human_reasons: Annotated[list[str], operator.add]


class Decision(TypedDict):
    """What agent 3 decided for one visit or one waiting customer."""

    case_id: str
    customer: str
    from_waiting_list: bool
    action: Literal["schedule", "human", "cancelled", "wait"]
    slot: str | None
    technician_id: str | None
    needs_human: bool
    urgent: bool
    reason: str
