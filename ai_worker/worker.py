import os

from celery import Celery

from graph.workflow import app as langgraph_app

BROKER = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/1")

celery_app = Celery("ai_tasks", broker=BROKER, backend=BACKEND)
celery_app.conf.update(
    task_track_started=True,   # exposes a STARTED state to the status endpoint
    result_expires=3600,       # results vanish from Redis after 1 hour
    task_soft_time_limit=240,  # stop runaway tasks (rate-limit waits can add a minute+)
    task_time_limit=270,
)


@celery_app.task(name="run_langgraph_agent")
def run_langgraph_agent(query: str):
    print(f"\n--- WORKER PICKED UP TASK: {query} ---")
    final_state = langgraph_app.invoke({"question": query})
    print("--- WORKER FINISHED TASK ---\n")
    return {
        "report": final_state["final_report"],
        "sources": final_state.get("sources", []),
        "grounded": final_state.get("grounded", False),
        "unsupported_claims": final_state.get("unsupported_claims", ""),
        "check_error": final_state.get("check_error", ""),
        "truncated": final_state.get("report_truncated", False),
        "queries_tried": final_state.get("queries_tried", []),
        
    }
