"""FAQ lookup (RAG): find the closest notes, then answer only from those notes."""
import csv
import os
from functools import lru_cache
from pathlib import Path

from langchain_core.vectorstores import InMemoryVectorStore
from langchain_openai import OpenAIEmbeddings

from app import offline
from app.llm import is_offline, word_faq_answer
from app.models import FaqAnswer

DATA = Path(__file__).parent.parent / "data"


def load_notes() -> list[str]:
    """One note per FAQ entry and one per price."""
    faq = (DATA / "faq.md").read_text(encoding="utf-8")
    notes = [part.strip() for part in faq.split("## ") if part.strip()]
    with open(DATA / "prices.csv", encoding="utf-8", newline="") as file:
        notes += [f"Price of {row['service']}: Rs {row['price_inr']}"
                  for row in csv.DictReader(file)]
    return notes


@lru_cache
def _store() -> InMemoryVectorStore:
    if is_offline():
        embeddings = offline.WordEmbeddings()
    else:
        embeddings = OpenAIEmbeddings(
            model=os.environ["EMBEDDING_MODEL"],
            api_key=os.environ["OPENROUTER_API_KEY"],
            base_url="https://openrouter.ai/api/v1",
            check_embedding_ctx_length=False,  # send plain text, not OpenAI token ids
        )
    store = InMemoryVectorStore(embeddings)
    store.add_texts(load_notes())
    return store


def answer_question(question: str, language: str) -> FaqAnswer:
    found = _store().similarity_search(question, k=3)
    return word_faq_answer(question, "\n\n".join(doc.page_content for doc in found), language)
