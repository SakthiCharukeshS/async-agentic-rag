from unittest.mock import MagicMock, patch

from graph import nodes
from graph.workflow import app, route_after_grade


def test_route_goes_to_report_when_results_ok():
    assert route_after_grade({"results_ok": True, "retries": 0}) == "generate_report"


def test_route_retries_when_results_bad():
    assert route_after_grade({"results_ok": False, "retries": 0}) == "rewrite_query"


def test_route_stops_after_max_retries():
    state = {"results_ok": False, "retries": nodes.MAX_RETRIES}
    assert route_after_grade(state) == "generate_report"


def _fake_llm(grades):
    """LLM stub: answers grading prompts from the `grades` list, other prompts with text."""
    grades = list(grades)

    def invoke(prompt):
        if "Reply with only 'yes' or 'no'" in prompt:
            return MagicMock(content=grades.pop(0))
        if "Reply with only the query text" in prompt:
            return MagicMock(content="better query")
        return MagicMock(content="REPORT")

    llm = MagicMock()
    llm.invoke.side_effect = invoke
    return llm


def _run(grades):
    tavily = MagicMock()
    tavily.search.return_value = {"results": [{"url": "https://x.com", "content": "fact"}]}
    with patch.object(nodes, "get_tavily", return_value=tavily), \
         patch.object(nodes, "get_llm", return_value=_fake_llm(grades)):
        out = app.invoke({"question": "q"})
    return out, tavily.search.call_count


def test_good_results_search_once():
    out, searches = _run(["yes"])
    assert out["final_report"] == "REPORT"
    assert searches == 1


def test_bad_then_good_searches_twice_with_new_query():
    out, searches = _run(["no", "yes"])
    assert searches == 2
    assert out["search_query"] == "better query"
    assert out["retries"] == 1


def test_always_bad_stops_after_max_retries():
    out, searches = _run(["no"] * (nodes.MAX_RETRIES + 1))
    assert searches == nodes.MAX_RETRIES + 1
    assert out["final_report"] == "REPORT"