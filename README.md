# Voice AI Agent: repair visit confirmation

Calls customers about tomorrow's repair visit, collects details, and builds the technician schedule.
All customers, phone numbers and prices are mock data. Phone calls are simulated.

## What it does (plain English)

1. **Calling agent** plays "Press 1 to confirm, 2 to cancel, 3 to reschedule" and saves every response.
2. **Detail agent** asks for the problem, landmark and time slot (Hindi or English), answers questions from a FAQ, and produces JSON.
3. **Decision agent** builds the schedule, fills free slots from the waiting list, and sends unclear or urgent cases to a human with a one-line reason.

![Flow](docs/flow_diagram.png)

## What to submit: where to find it

| Item | Location |
|---|---|
| Code and setup steps | this folder, this README |
| Demo video (about 3 minutes) | `docs/demo_video.mp4` |
| Two LangSmith traces | `docs/langsmith_traces.md` |
| Flow diagram | `docs/flow_diagram.png` |
| Integration design (one page) | `docs/integration_design.pdf` |
| Results for the 8 test cases | `docs/test_results.md` |
| 10 training examples (JSON Lines) | `data/finetune.jsonl` |
| FAQ and price list | `data/faq.md` |
| Sample run and database query output | `outputs/` |

## Setup

Needs Python 3.11 or newer and Docker.

```bash
docker compose up -d                              # PostgreSQL, MongoDB, Ollama
docker compose exec ollama ollama pull qwen2.5:3b # open-source model, about 2 GB
python -m venv .venv
source .venv/bin/activate                         # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                              # Windows: copy .env.example .env
```

No model? Set `LLM_PROVIDER=rules` in `.env`. A small Hindi and English parser then replaces the model.

## Run

```bash
python scripts/run_day.py                # all 10 calls, waiting list, human handoff
python scripts/run_day.py --interactive  # you type the customer's replies
python scripts/show_db.py                # schema rule, SQL query, MongoDB document and query
python scripts/run_tests.py              # the 8 assignment cases -> docs/test_results.md
pytest -q                                # automated tests
```

Run `run_day.py` before `show_db.py`.

### Spoken calls (optional)

```bash
pip install -r requirements-speech.txt
bash scripts/download_models.sh          # about 1.5 GB download; on Windows use Git Bash
python scripts/voice_call.py V01         # synthesized customer voice
python scripts/voice_call.py V01 problem.wav landmark.wav time.wav   # your own recordings
```

## Tools used (all open source except LangSmith)

| Purpose | Tool |
|---|---|
| Agent graph, state, routing, human handoff | LangGraph |
| Prompts, model calls, structured output, retriever | LangChain |
| Language model | Qwen 2.5 served by Ollama |
| Text to speech | Piper voices through sherpa-onnx |
| Speech to text | Whisper (English), Meta Omnilingual ASR (Hindi) |
| Databases | PostgreSQL, MongoDB (server-side licence is source-available) |
| Tracing | LangSmith (hosted service, free tier; required by the assignment) |

Check each model's licence before any commercial use; some Piper voices have their own terms.

## Why each kind of data is in that database

| Data | Database | Reason |
|---|---|---|
| Customers, technicians, visits, waiting list | PostgreSQL | Fixed fields linked by keys; joins are needed |
| Call responses | PostgreSQL | One small row per attempt; easy to count and audit |
| Final schedule | PostgreSQL | Must never double book, so it needs constraints and transactions |
| Call transcripts | MongoDB | A list of turns whose length differs for every call |
| Extracted JSON | MongoDB | Shape can change when new questions are added |
| Agent decision logs | MongoDB | Append-only records, searched by flags such as `sent_to_human` |

## How double booking is prevented

A partial unique index on `schedule (technician_id, visit_date, slot)` ignores cancelled rows (`data/schema.sql`).
Even if two processes try at the same moment, PostgreSQL rejects the second insert and the code tries the next technician.
A reschedule runs in one transaction, so the old booking survives if the new slot cannot be taken.

## Design decisions

| Decision | Reason |
|---|---|
| Safety, opt-out and "not home" use keyword rules before any model | A model must not be able to miss them |
| Scheduling uses fixed rules, not a model | Repeatable, explainable, one reason per choice |
| A model failure sends the case to a human | Never guess a booking |
| One follow-up for a vague time | Avoids annoying the customer |
| A held visit keeps its slot | A person decides before it is given away |
| "Do not call me again" keeps the visit on hold | Opting out of calls is not the same as cancelling |
| Retrieval matches keyword phrases | Six FAQ entries do not need embeddings; unknown questions are not matched to a price |

## Folder map

| Path | Contents |
|---|---|
| `app/graph.py` | LangGraph: nodes, routing, human handoff |
| `app/agents/` | The three agents |
| `app/llm.py`, `app/rag.py`, `app/guards.py` | Model calls, FAQ retrieval, safety rules |
| `app/db_pg.py`, `app/db_mongo.py` | Database access |
| `app/telephony.py`, `app/speech.py` | Simulated phone and spoken version |
| `data/`, `scripts/`, `tests/` | Mock data, commands, tests |

## What was verified, and limitations

- The 8 cases, the recorded outputs and the demo video use `LLM_PROVIDER=rules`. The Ollama path was checked against a stand-in server, not a real model.
- Hindi speech recognition is approximate, especially for short replies. Unrecognised answers trigger a follow-up or a human.
- Keyword rules cover common phrasings only; a production system would also need a classifier and review of missed cases.
- Dates are limited to tomorrow and the day after. Technician skills and travel time are not modelled.
- Voice mode takes recorded files, not a live microphone or phone line.
- The graph checkpoint is in memory; production would persist it in PostgreSQL.
