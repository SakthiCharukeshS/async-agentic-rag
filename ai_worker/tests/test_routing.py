from unittest.mock import MagicMock, patch

from langgraph.graph import END

from graph import nodes
from graph.workflow import app, route_after_check, route_after_grade


# ---------- routing functions ----------

def test_route_goes_to_report_when_results_ok():
    assert route_after_grade({"results_ok": True, "retries": 0}) == "generate_report"


def test_route_retries_when_results_bad():
    assert route_after_grade({"results_ok": False, "retries": 0}) == "rewrite_query"


def test_route_stops_after_max_retries():
    state = {"results_ok": False, "retries": nodes.MAX_RETRIES}
    assert route_after_grade(state) == "generate_report"


def test_check_route_finishes_when_grounded():
    assert route_after_check({"grounded": True, "report_attempts": 1}) == END


def test_check_route_redrafts_when_issues_found():
    state = {"grounded": False, "unsupported_claims": "- claim A", "report_attempts": 1}
    assert route_after_check(state) == "generate_report"


def test_check_route_skips_redraft_when_no_concrete_issues():
    # e.g. the fact-check itself failed: nothing specific to fix, so don't redraft
    state = {"grounded": False, "unsupported_claims": "", "report_attempts": 1}
    assert route_after_check(state) == END


def test_check_route_stops_after_max_report_retries():
    state = {
        "grounded": False,
        "unsupported_claims": "- claim A",
        "report_attempts": nodes.MAX_REPORT_RETRIES + 1,
    }
    assert route_after_check(state) == END


# ---------- full graph runs with a fake LLM and fake search ----------

def fake_llm(grades, verdicts=("VERDICT: OK",)):
    """LLM stub. Answers grading, rewrite, fact-check and report prompts differently."""
    grades, verdicts = list(grades), list(verdicts)
    llm = MagicMock()
    llm.prompts = []

    def invoke(prompt):
        llm.prompts.append(prompt)
        if "Reply with only 'yes' or 'no'" in prompt:
            return MagicMock(content=grades.pop(0))
        if "Reply with only the query text" in prompt:
            return MagicMock(content="better query")
        if "strict fact-checker" in prompt:
            return MagicMock(content=verdicts.pop(0))
        return MagicMock(content="REPORT")

    llm.invoke.side_effect = invoke
    return llm


def run(grades, verdicts=("VERDICT: OK",)):
    tavily = MagicMock()
    tavily.search.return_value = {"results": [{"url": "https://x.com", "content": "fact"}]}
    llm = fake_llm(grades, verdicts)
    with patch.object(nodes, "get_tavily", return_value=tavily), \
         patch.object(nodes, "get_llm", return_value=llm):
        out = app.invoke({"question": "q"})
    return out, tavily.search.call_count, llm


def test_good_results_search_once():
    out, searches, _ = run(["yes"])
    assert out["final_report"] == "REPORT"
    assert out["sources"] == ["https://x.com"]
    assert out["grounded"] is True
    assert searches == 1


def test_bad_then_good_searches_twice_with_new_query():
    out, searches, _ = run(["no", "yes"])
    assert searches == 2
    assert out["search_query"] == "better query"
    assert out["retries"] == 1
    assert out["queries_tried"] == ["q", "better query"]


def test_always_bad_stops_after_max_retries():
    out, searches, _ = run(["no"] * (nodes.MAX_RETRIES + 1))
    assert searches == nodes.MAX_RETRIES + 1
    assert out["final_report"] == "REPORT"


def test_rewrite_prompt_lists_earlier_queries():
    _, _, llm = run(["no", "no", "yes"])
    rewrite_prompts = [p for p in llm.prompts if "Reply with only the query text" in p]
    assert len(rewrite_prompts) == 2
    assert "- q" in rewrite_prompts[0]
    assert "- better query" in rewrite_prompts[1]  # second rewrite sees the first rewrite
