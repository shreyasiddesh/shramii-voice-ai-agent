"""Retrieval-augmented answers from the FAQ and price list.

Retrieval is keyword-phrase overlap: transparent, and enough for six entries.
An entry is used only if the question covers most of one of its keyword phrases,
so "how much will the repair cost" does not match any price.
"""
import re
from functools import lru_cache

from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever

from app import config, llm

STOP = {"the", "a", "an", "is", "are", "do", "you", "what", "how", "much", "of", "for", "will", "can",
        "i", "my", "to", "it", "by", "in", "your", "me", "please", "does", "be", "ka", "ki", "hai", "kya"}
UNKNOWN = "I do not have that information. I will ask a team member to call you with the answer."


def tokens(text):
    words = re.findall(r"[a-z0-9\u0900-\u097F]+", text.lower().replace("\u093c", ""))
    return {w.rstrip("s") if w.isascii() and len(w) > 3 else w for w in words if w not in STOP}


@lru_cache
def entries():
    text = (config.ROOT / "data" / "faq.md").read_text(encoding="utf-8")
    docs = []
    for block in text.split("\n## ")[1:]:
        title, keywords, answer = block.strip().split("\n", 2)
        docs.append(Document(page_content=answer.strip(),
                             metadata={"title": title, "keywords": keywords.removeprefix("keywords: ")}))
    return docs


class FaqRetriever(BaseRetriever):
    threshold: float = 0.6

    def _get_relevant_documents(self, query, *, run_manager):
        q = tokens(query)
        scored = []
        for doc in entries():
            best = max((len(q & p) / len(p), len(q & p))
                       for p in (tokens(k) for k in doc.metadata["keywords"].split(",")) if p)
            if best[0] >= self.threshold:
                scored.append((best, doc))
        return [d for _, d in sorted(scored, key=lambda x: x[0], reverse=True)[:1]]


def answer(question: str):
    """Return (answered, text)."""
    docs = FaqRetriever().invoke(question)
    if not docs:
        return False, UNKNOWN
    result = llm.faq_chain().invoke({"context": docs[0].page_content, "question": question})
    return (True, result.answer) if result.answerable else (False, UNKNOWN)
