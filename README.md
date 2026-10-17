# async-agentic-rag
## Quick start

1. Copy `.env.example` to `.env` and add your `GROQ_API_KEY` and `TAVILY_API_KEY`.
2. Make sure Docker Desktop is running, then:
```
   docker compose up --build
```
3. Start a research task:
```
   curl -X POST http://localhost/research -H "Content-Type: application/json" -d "{\"query\": \"your question\"}"
```
4. Poll for the result:
```
   curl http://localhost/status/<task_id>
```
   Status goes `Queued` → `Running` → `Completed` (or `Failed` with an error message).

## Architecture
Client → Nginx (rate limit) → FastAPI → Redis → Celery worker → LangGraph (Tavily search → Groq report)
