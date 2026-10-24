from typing import TypedDict


class AgentState(TypedDict, total=False):
    question: str            # the user's original question
    search_query: str        # the query actually sent to the search engine
    queries_tried: list      # every query used so far (so rewrites can't repeat)
    web_results: str         # text returned by the latest search
    sources: list            # URLs of the latest search results
    results_ok: bool         # did the grader say the results are good enough?
    retries: int             # how many times we rewrote the query
    final_report: str        # the latest report draft
    report_attempts: int     # how many drafts we have written
    grounded: bool           # did the fact-check say every claim is supported?
    unsupported_claims: str  # the fact-checker's list of problems (if any)
    check_error: str         # why the fact-check could not give a verdict (if it couldn't)
    report_truncated: bool   # True if the report hit the output limit and may be cut off
