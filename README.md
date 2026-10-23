# Async Agentic RAG: Multi-Agent Research API

Ask a question and get a `task_id` back instantly. A background worker searches the web, grades the results, writes a cited report, and fact-checks it against its own sources. You poll for the result.

```
Client → Nginx (rate limit) → FastAPI → Redis → Celery worker → LangGraph agent
```

## Why it's built this way
- **AI problem:** a plain LLM answer can hallucinate. The agent only writes from retrieved sources, retries weak searches, and fact-checks its own report.
- **Engineering problem:** LLM calls take 5-75 seconds, which would block a web server. The API returns immediately and the work runs in a Celery worker, with results polled from Redis.

## Agent flow
1. **Search** the web (Tavily).
2. **Grade** the results. If weak, **rewrite** the query (a clearly different one) and search again, up to 2 retries.
3. **Write** a report using only the sources, with a URL next to each claim.
4. **Fact-check** the report against the sources. If it lists concrete problems, redraft once.

## Quick start
1. Copy `.env.example` to `.env` and fill in `GROQ_API_KEY` and `TAVILY_API_KEY`.
2. Start Docker Desktop, then:
```
   docker compose up --build
```
3. Start a task:
```
   curl -X POST http://localhost/research -H "Content-Type: application/json" -d "{\"query\": \"latest advances in solid-state batteries\"}"
```
4. Poll for the result:
```
   curl http://localhost/status/<task_id>
```

Status goes `Queued`, `Running`, then `Completed` (or `Failed` with an error).

## Example result
```json
{
  "status": "Completed",
  "result": {
    "report": "...",
    "sources": ["https://..."],
    "grounded": true,
    "unsupported_claims": "",
    "check_error": "",
    "queries_tried": ["latest advances in solid-state batteries"]
  }
}
```
`grounded` is the fact-checker's verdict. If it is `false`, `unsupported_claims` lists what it flagged, or `check_error` says why no verdict was possible.

## Tests
```
cd ai_worker && pip install -r requirements.txt pytest && python -m pytest tests
cd web_api && pip install -r requirements.txt pytest httpx && python -m pytest tests
```
Tests run on every push via GitHub Actions. They use fake search and LLM calls, so no API keys are needed.

## Limitations
- The fact-checker is the same small model as the writer, so `grounded` is a signal, not proof.
- Groq's free tier allows about 8K tokens per minute, so a task can take up to about a minute when rate-limited.
- Web search only. Searching your own documents is on the roadmap.
