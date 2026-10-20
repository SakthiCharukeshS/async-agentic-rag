from typing import TypedDict


class AgentState(TypedDict, total=False):
    question: str          # the user's original question
    search_query: str      # the query actually sent to the search engine
    web_results: str       # text returned by the search
    results_ok: bool       # did the grader say the results are good enough?
    retries: int           # how many times we rewrote the query
    final_report: str      # the finished report