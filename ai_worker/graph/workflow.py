from langgraph.graph import StateGraph, END

from .nodes import (
    MAX_REPORT_RETRIES,
    MAX_RETRIES,
    check_report,
    generate_report,
    grade_results,
    rewrite_query,
    search_web,
)
from .state import AgentState


def route_after_grade(state: AgentState) -> str:
    """Good results, or retries used up -> write the report. Otherwise rewrite and retry."""
    if state.get("results_ok") or state.get("retries", 0) >= MAX_RETRIES:
        return "generate_report"
    return "rewrite_query"


def route_after_check(state: AgentState) -> str:
    """Finish if the report is grounded, the check gave no concrete issues to fix (for
    example the check itself failed), or the drafts are used up. Otherwise redraft."""
    if (
        state.get("grounded")
        or not state.get("unsupported_claims")
        or state.get("report_attempts", 0) > MAX_REPORT_RETRIES
    ):
        return END
    return "generate_report"


# 1. Initialize State
workflow = StateGraph(AgentState)

# 2. Add Nodes
workflow.add_node("search_web", search_web)
workflow.add_node("grade_results", grade_results)
workflow.add_node("rewrite_query", rewrite_query)
workflow.add_node("generate_report", generate_report)
workflow.add_node("check_report", check_report)

# 3. Connect the Flow:
#    search -> grade -> (report | rewrite -> search ...)
#    report -> fact-check -> (done | report again)
workflow.set_entry_point("search_web")
workflow.add_edge("search_web", "grade_results")
workflow.add_conditional_edges(
    "grade_results",
    route_after_grade,
    {"generate_report": "generate_report", "rewrite_query": "rewrite_query"},
)
workflow.add_edge("rewrite_query", "search_web")
workflow.add_edge("generate_report", "check_report")
workflow.add_conditional_edges(
    "check_report",
    route_after_check,
    {"generate_report": "generate_report", END: END},
)

# 4. Compile it into an app
app = workflow.compile()
