from celery import Celery
import time
import os

CELERY_BROKER = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
celery_app = Celery("ai_tasks", broker=CELERY_BROKER, backend=CELERY_BROKER)

@celery_app.task(name="run_langgraph_agent")
def run_langgraph_agent(query: str):
    print(f"\n--- WORKER PICKED UP TASK: {query} ---")
    
    # Simulating the heavy AI LangGraph execution time (15 seconds)
    time.sleep(15) 
    
    mock_report = f"Here is your AI generated report about: '{query}'. It is fully researched."
    print("--- WORKER FINISHED TASK ---\n")
    
    return mock_report