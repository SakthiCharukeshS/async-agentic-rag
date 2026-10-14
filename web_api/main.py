from fastapi import FastAPI
from pydantic import BaseModel
from celery import Celery
from celery.result import AsyncResult
import os

app = FastAPI(title="Async Agentic RAG API")

CELERY_BROKER = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
celery_app = Celery("ai_tasks", broker=CELERY_BROKER, backend=CELERY_BROKER)

class ResearchQuery(BaseModel):
    query: str

@app.post("/research")
async def start_research(request: ResearchQuery):
    # Send task to Celery/Redis queue
    task = celery_app.send_task("run_langgraph_agent", args=[request.query])
    return {"task_id": task.id, "status": "Processing in background"}

@app.get("/status/{task_id}")
async def get_status(task_id: str):
    # Check Redis for task status
    task_result = AsyncResult(task_id, app=celery_app)
    
    if task_result.ready():
        return {"task_id": task_id, "status": "Completed", "result": task_result.result}
    else:
        return {"task_id": task_id, "status": "Still Processing..."}