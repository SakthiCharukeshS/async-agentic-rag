import os

from celery import Celery
from celery.result import AsyncResult
from fastapi import FastAPI
from pydantic import BaseModel, Field

app = FastAPI(title="Async Agentic RAG API")

BROKER = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/1")
celery_app = Celery("ai_tasks", broker=BROKER, backend=BACKEND)


class ResearchQuery(BaseModel):
    query: str = Field(min_length=3, max_length=500)


@app.post("/research", status_code=202)
def start_research(request: ResearchQuery):
    task = celery_app.send_task("run_langgraph_agent", args=[request.query])
    return {"task_id": task.id, "status": "Processing in background"}


@app.get("/status/{task_id}")
def get_status(task_id: str):
    result = AsyncResult(task_id, app=celery_app)

    if result.state == "SUCCESS":
        return {"task_id": task_id, "status": "Completed", "result": result.result}
    if result.state == "FAILURE":
        # result.result is the exception object; stringify it so JSON encoding works
        return {"task_id": task_id, "status": "Failed", "error": str(result.result)}
    if result.state == "STARTED":
        return {"task_id": task_id, "status": "Running"}
    return {"task_id": task_id, "status": "Queued"}

@app.get("/health")
def health():
    return {"status": "ok"}
