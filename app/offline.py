"""A stand-in for the AI model so the flow can be tested without keys or internet.

It only matches simple phrases. It is NOT the real agent: use it for tests and dry runs.
"""
import re
import zlib

from langchain_core.embeddings import Embeddings

from app.models import CustomerReply, FaqAnswer

HINDI = re.compile(r"[\u0900-\u097F]|\b(nahi|hai|mera|ghar|kal|baje|paas|kitna)\b", re.I)
NOT_HOME = re.compile(r"not be home|won'?t be home|not at home|ghar par nahi|घर पर नहीं", re.I)
TIMES = [
    (r"after lunch|afternoon|दोपहर", ["14-16", "16-18"]),
    (r"morning|सुबह", ["09-11", "11-13"]),
    (r"\b9\b", ["09-11"]),
    (r"\b11\b", ["11-13"]),
    (r"\b2\b|दो बजे", ["14-16"]),
    (r"\b4\b|चार बजे", ["16-18"]),
]
STOPWORDS = set("a an the is are do does i you your my to for of on in it will be can how "
                "what which much many there have need".split())


def _words(value: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"\w+", value.lower()) if w not in STOPWORDS}


def understand_reply(reply: str, asked: str | None, booked_slot: str) -> CustomerReply:
    not_home = bool(NOT_HOME.search(reply))
    question = reply if reply.rstrip().endswith("?") else None
    slots: list[str] = []
    if asked == "slot" and not question:
        slots = next((s for pattern, s in TIMES if re.search(pattern, reply, re.I)), [])
        if not slots and re.search(r"\b(same|yes|fine)\b|हाँ|ठीक", reply, re.I):
            slots = [booked_slot]
    plain = not (not_home or question)
    return CustomerReply(
        language="hi" if HINDI.search(reply) else "en",
        intent="not_home" if not_home else "details",
        appliance_problem=reply if plain and asked == "problem" else None,
        landmark=reply if plain and asked == "landmark" else None,
        possible_slots=slots,
        question=question,
        danger=None,
    )


def word_faq_answer(question: str, notes: str) -> FaqAnswer:
    """Found only if a single note contains every important word of the question."""
    for note in notes.split("\n\n"):
        if _words(question) and _words(question) <= _words(note):
            return FaqAnswer(found=True, answer=note.split("\n")[-1])
    return FaqAnswer(found=False, answer="")


class WordEmbeddings(Embeddings):
    """Counts words in fixed buckets, so texts sharing words score as similar."""

    def embed_query(self, text: str) -> list[float]:
        vector = [0.0] * 512
        for word in _words(text):
            vector[zlib.crc32(word.encode()) % 512] += 1.0
        vector[0] += 0.01  # never an all-zero vector
        return vector

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(text) for text in texts]
