from typing import TypedDict

class AgentState(TypedDict):
    question: str
    web_results: str
    final_report: str
    results_ok: bool