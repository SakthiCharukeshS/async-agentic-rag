# Async Agentic RAG: Multi-Agent Research API

Ask a question and get a `task_id` back instantly. A background worker searches the web, grades the results, writes a cited report, and fact-checks it against its own sources. You poll for the result.

```
Client → Nginx (rate limit) → FastAPI → Redis → Celery worker → LangGraph agent
```

## Why it's built this way
- **AI problem:** a plain LLM answer can hallucinate. The agent only writes from retrieved sources, retries weak searches, and fact-checks its own report.
- **Engineering problem:** LLM calls take 5-75 seconds, which would block a web server. The API returns immediately and the work runs in a Celery worker, with results polled from Redis.

## Tech stack

| Layer | Tool | Role |
|-------|------|------|
| Gateway | Nginx | Routing and rate limiting (2 requests/second per IP) |
| API | FastAPI | Accepts requests, returns a `task_id`, serves task status |
| Broker and results | Redis | Task queue and result storage (results expire after 1 hour) |
| Worker | Celery | Runs the agent in the background |
| Agent | LangGraph, LangChain | Orchestrates search, grading, writing and fact-checking |
| LLM | Groq (`openai/gpt-oss-20b` by default) | Grading, rewriting, writing, fact-checking |
| Search | Tavily | Live web search |
| Deployment | Docker Compose | Runs all four services locally |
| Quality | pytest, GitHub Actions | Tests on every push |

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
3. Start a task (Windows Command Prompt syntax):
```
   curl -X POST http://localhost/research -H "Content-Type: application/json" -d "{\"query\": \"latest advances in solid-state batteries\"}"
```
   On macOS or Linux, use `-d '{"query": "latest advances in solid-state batteries"}'`.
4. Poll for the result:
```
   curl http://localhost/status/<task_id>
```

Status goes `Queued`, `Running`, then `Completed` (or `Failed` with an error).

## API

| Method | Path | Description |
|--------|------|-------------|
| POST | `/research` | Body: `{"query": "..."}` (3-500 characters). Returns `202` and a `task_id`. |
| GET | `/status/{task_id}` | Returns the status and, when done, the result. |
| GET | `/health` | Returns `{"status": "ok"}`. |

Nginx returns `429` if you send requests faster than the rate limit.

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
    "truncated": false,
    "queries_tried": ["latest advances in solid-state batteries"]
  }
}
```
- `grounded`: the fact-checker's verdict. If `false`, `unsupported_claims` lists what it flagged, or `check_error` says why no verdict was possible.
- `truncated`: `true` if the report hit its output limit and may be cut off.
- `sources`: the URLs retrieved for the final search, not only the ones cited in the report.
- `queries_tried`: every search query used, including rewrites.

## Configuration

| Variable | Required | Description |
|----------|----------|-------------|
| `GROQ_API_KEY` | yes | Groq API key |
| `TAVILY_API_KEY` | yes | Tavily API key |
| `GROQ_MODEL` | no | Overrides the default model (`openai/gpt-oss-20b`) |

Retry limits, token budgets and source length are constants at the top of `ai_worker/graph/nodes.py`.

## Project structure
```
.
├── docker-compose.yml
├── .env.example
├── .github/workflows/ci.yml
├── nginx/nginx.conf
├── web_api/
│   ├── main.py
│   └── tests/
└── ai_worker/
    ├── worker.py
    ├── graph/
    │   ├── state.py
    │   ├── nodes.py
    │   └── workflow.py
    └── tests/
```

## Tests
```
cd ai_worker && pip install -r requirements.txt pytest && python -m pytest tests
cd web_api && pip install -r requirements.txt pytest httpx && python -m pytest tests
```
Tests run on every push via GitHub Actions. They use fake search and LLM calls, so no API keys are needed.

## Limitations
- The fact-checker is the same small model as the writer, so `grounded` is a signal, not proof. Results can vary between runs.
- Groq's free tier has per-minute and per-day token limits, so a task can take up to about a minute when rate-limited, and only a limited number of tasks fit in a day.
- Web search only. Searching your own documents is on the roadmap.
- No authentication on the API.

## Roadmap
- [x] Async pipeline: Nginx, FastAPI, Redis, Celery
- [x] Search, grade and query-rewrite loop
- [x] Report fact-check with redraft
- [x] Tests and CI
- [ ] Local document retrieval (pgvector) before web search
- [ ] Postgres storage for finished reports
- [ ] API key authentication

## Resources used
- [LangGraph documentation](https://langchain-ai.github.io/langgraph/): graphs, conditional edges and state
- [FastAPI documentation](https://fastapi.tiangolo.com/)
- [Celery documentation](https://docs.celeryq.dev/)
- [Redis documentation](https://redis.io/docs/)
- [Nginx documentation](https://nginx.org/en/docs/): `limit_req` rate limiting
- [Docker Compose documentation](https://docs.docker.com/compose/)
- [Groq documentation](https://console.groq.com/docs): [rate limits](https://console.groq.com/docs/rate-limits) and [model deprecations](https://console.groq.com/docs/deprecations)
- [Tavily documentation](https://docs.tavily.com/)
- [pytest documentation](https://docs.pytest.org/)
- [GitHub Actions documentation](https://docs.github.com/actions)