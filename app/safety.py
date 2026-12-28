"""Keyword checks that do not depend on the AI model, for things we must never miss."""
import re

DANGER = re.compile(
    r"burning|burnt smell|smoke|spark|electric shock|gas leak|on fire"
    r"|jalne ki|jal raha|dhua|चिंगारी|धुआ|धुँआ|जलने की|जल रहा|करंट",
    re.IGNORECASE,
)
DO_NOT_CALL = re.compile(
    r"(do not|don'?t|never|stop) call(ing)?( me)?\b(?! (before|after|until|at)\b)"
    r"|dobara (call|phone) mat|दोबारा (कॉल|फ़ोन|फोन) मत",
    re.IGNORECASE,
)


def mentions_danger(reply: str) -> bool:
    return bool(DANGER.search(reply))


def asks_not_to_be_called(reply: str) -> bool:
    return bool(DO_NOT_CALL.search(reply))
