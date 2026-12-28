"""LangChain model calls: prompts and structured output.

LLM_PROVIDER=ollama uses an open-source model served by Ollama.
LLM_PROVIDER=rules uses a small Hindi/English parser behind the same Runnable
interface, so the graph runs and is testable with no model at all.
"""
import re
from typing import Literal, Optional

from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda
from pydantic import BaseModel, Field

from app import config


class CallDetails(BaseModel):
    """Structured form of what the customer said."""
    problem: Optional[str] = Field(None, description="Appliance problem in the customer's words")
    landmark: Optional[str] = Field(None, description="Address landmark")
    preferred_slot: Optional[Literal["S1", "S2", "S3", "S4"]] = Field(
        None, description="S1=9-11am, S2=11am-1pm, S3=2-4pm (after lunch), S4=4-6pm (evening)")
    preferred_day: Literal["tomorrow", "day_after", "unspecified"] = "unspecified"
    time_certainty: Literal["clear", "vague", "missing"] = "missing"
    language: Literal["en", "hi"] = "en"


class FaqAnswer(BaseModel):
    answerable: bool = Field(description="True only if the context directly answers the question")
    answer: str = ""


EXTRACT_PROMPT = ChatPromptTemplate.from_messages([
    ("system",
     "You convert a repair customer's replies (Hindi, Hinglish or English) into JSON.\n"
     "Slots: S1=9-11am, S2=11am-1pm, S3=2-4pm (after lunch, dopahar), S4=4-6pm (evening, shaam).\n"
     "time_certainty is 'vague' for words like maybe, sometime, shayad; 'missing' if no time is given.\n"
     "Never invent a value. Use null when the customer did not say it."),
    ("human", "Problem reply: {problem}\nLandmark reply: {landmark}\nTime reply: {time}"),
])

FAQ_PROMPT = ChatPromptTemplate.from_messages([
    ("system", "Answer only from the context. If the context does not directly answer the question, "
               "set answerable to false. Do not guess prices."),
    ("human", "Context:\n{context}\n\nQuestion: {question}"),
])

SLOT_PATTERNS = [
    ("S1", r"\b9\b|nine|\b10\b|9 to 11|morning|subah|सुबह|नौ बजे|दस बजे"),
    ("S2", r"11 to 1|\b11\b|eleven|before lunch|noon|12 baje|बारह|ग्यारह"),
    ("S3", r"after lunch|afternoon|2 to 4|\b2\b|\b3\b|two to four|dopahar|दोपहर|लंच के बाद|lunch ke baad"),
    ("S4", r"4 to 6|\b4 (pm|baje)|\b5\b|four to six|evening|shaam|शाम|चार बजे"),
]
VAGUE = r"maybe|sometime|not sure|probably|around|shayad|dekhte|शायद|कभी भी|any ?time|whenever"


def parse_time(text: str):
    """Return (slot, certainty). The earliest time mentioned in the text wins."""
    t = text.lower()
    found = [(m.start(), slot) for slot, pat in SLOT_PATTERNS if (m := re.search(pat, t))]
    # "2 to 4" contains "4": the earliest match decides.
    slot = min(found)[1] if found else None
    if re.search(VAGUE, t):
        return slot, "vague"
    return slot, "clear" if slot else "missing"


def parse_day(text: str) -> str:
    t = text.lower()
    if re.search(r"day after|parso|परसों", t):
        return "day_after"
    if re.search(r"tomorrow|\bkal\b|कल", t):
        return "tomorrow"
    return "unspecified"


def _rules_extract(prompt_value) -> CallDetails:
    body = prompt_value.to_messages()[-1].content
    parts = dict(re.findall(r"^(Problem|Landmark|Time) reply: (.*)$", body, re.M))
    problem, landmark, time = (parts.get(k, "").strip() for k in ("Problem", "Landmark", "Time"))
    slot, certainty = parse_time(time)
    hindi = bool(re.search(r"[\u0900-\u097F]|\b(hai|nahi|raha|rahi|ke paas|baje)\b", body))
    return CallDetails(problem=problem or None, landmark=landmark or None, preferred_slot=slot,
                       preferred_day=parse_day(time), time_certainty=certainty,
                       language="hi" if hindi else "en")


def _chat():
    from langchain_ollama import ChatOllama
    return ChatOllama(model=config.OLLAMA_MODEL, base_url=config.OLLAMA_BASE_URL, temperature=0,
                      client_kwargs={"timeout": 60})


def extraction_chain():
    if config.LLM_PROVIDER == "ollama":
        model = _chat().with_structured_output(CallDetails, method="json_schema")
    else:
        model = RunnableLambda(_rules_extract, name="rules_extractor")
    return (EXTRACT_PROMPT | model).with_config(run_name="extract_details")


def faq_chain():
    """Grounded answer over retrieved context. Rules mode returns the retrieved text itself."""
    if config.LLM_PROVIDER == "ollama":
        model = _chat().with_structured_output(FaqAnswer, method="json_schema")
    else:
        model = RunnableLambda(
            lambda p: FaqAnswer(answerable=True,
                                answer=p.to_messages()[-1].content.split("Context:\n")[1]
                                .split("\n\nQuestion:")[0]),
            name="rules_answer")
    return (FAQ_PROMPT | model).with_config(run_name="answer_from_faq")
