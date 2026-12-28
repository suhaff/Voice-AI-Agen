"""Everything the agent can say, in English and Hindi."""
from app.models import SLOTS

MESSAGES = {
    "menu": {
        "en": "Hello {name}, this is the appliance repair service about your {appliance}. "
        "Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule. "
        "(विज़िट पक्की करने के लिए 1, रद्द करने के लिए 2, समय बदलने के लिए 3 दबाएँ।)",
    },
    "wrong_key": {"en": "Sorry, that is not a valid choice."},
    "wrong_key_end": {"en": "Sorry, I could not get your choice. A colleague will call you."},
    "confirmed": {"en": "Thank you, your visit is confirmed."},
    "reschedule": {"en": "Sure, let us find another time."},
    "cancelled": {
        "en": "Your visit is cancelled. Thank you for telling us.",
        "hi": "आपकी विज़िट रद्द कर दी गई है। बताने के लिए धन्यवाद।",
    },
    "ask_problem": {
        "en": "What is the problem with your {appliance}?",
        "hi": "आपके उपकरण में क्या समस्या है?",
    },
    "ask_landmark": {
        "en": "Is there a landmark near your address?",
        "hi": "आपके पते के पास कोई पहचान की जगह है?",
    },
    "ask_slot": {
        "en": "Which time suits you tomorrow: {slots}?",
        "hi": "कल कौन सा समय ठीक रहेगा: {slots}?",
    },
    "slot_full": {
        "en": "Sorry, {slot} is full.",
        "hi": "माफ़ कीजिए, {slot} का समय भर चुका है।",
    },
    "not_home": {
        "en": "No problem, I have released that time.",
        "hi": "कोई बात नहीं, मैंने वह समय हटा दिया है।",
    },
    "unclear": {"en": "Sorry, I did not get that.", "hi": "माफ़ कीजिए, मैं समझ नहीं पाया।"},
    "faq_unknown": {
        "en": "I do not have that information. A colleague will call you back about it.",
        "hi": "मेरे पास यह जानकारी नहीं है। हमारे साथी आपको फ़ोन करके बताएँगे।",
    },
    "danger": {
        "en": "Please stop using the appliance. If it is safe, switch it off at the wall. "
        "I am passing this to a colleague as urgent.",
        "hi": "कृपया उपकरण का इस्तेमाल बंद करें। सुरक्षित हो तो मेन स्विच बंद कर दें। "
        "मैं इसे तुरंत अपने साथी को भेज रहा हूँ।",
    },
    "do_not_call": {
        "en": "Understood. We will not call you again. Goodbye.",
        "hi": "ठीक है, हम आपको दोबारा फ़ोन नहीं करेंगे। नमस्ते।",
    },
    "human": {
        "en": "I will ask a colleague to call you and sort this out.",
        "hi": "हमारे साथी आपको फ़ोन करके इसमें मदद करेंगे।",
    },
    "done": {
        "en": "All set. A technician will come tomorrow, {slot}. Goodbye.",
        "hi": "सब तय है। तकनीशियन कल {slot} के बीच आएगा। नमस्ते।",
    },
    "no_answer": {"en": "(No answer. The call has ended.)"},
}


def text(key: str, language: str = "en", **values: str) -> str:
    versions = MESSAGES[key]
    return versions.get(language, versions["en"]).format(**values)


def slot_list(slots: list[str], language: str = "en") -> str:
    return (" या " if language == "hi" else " or ").join(SLOTS[s] for s in slots)
