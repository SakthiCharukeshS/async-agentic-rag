from celery import Celery
import os
from graph.workflow import app as langgraph_app

CELERY_BROKER = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
celery_app = Celery("ai_tasks", broker=CELERY_BROKER, backend=CELERY_BROKER)

@celery_app.task(name="run_langgraph_agent")
def run_langgraph_agent(query: str):
    print(f"\n--- WORKER PICKED UP TASK: {query} ---")
    
    # Feed the user's question into LangGraph
    inputs = {"question": query}
    
    # Run the graph (this will search the web, then write the report)
    final_state = langgraph_app.invoke(inputs)
    
    print("--- WORKER FINISHED TASK ---\n")
    
    # Return the final generated text back to Redis
    return final_state["final_report"]