# LangSmith traces

**To be completed before submission.** These need your own LangSmith account.

1. Create a free key at smith.langchain.com.
2. In `.env` set `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY=...` (never commit or zip `.env`).
3. Run `python scripts/make_traces.py` and paste the two printed links below.

| Run | What to look at | Public link |
|---|---|---|
| Successful | All steps green; visit confirmed | paste here |
| Failed | Model unreachable: `extract_details` step is red, then the graph holds the visit for a human | paste here |
