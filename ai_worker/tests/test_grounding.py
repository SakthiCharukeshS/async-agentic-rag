from unittest.mock import MagicMock, patch

from graph import nodes
from tests.test_routing import run


def _check(reply):
    llm = MagicMock()
    llm.invoke.return_value = MagicMock(content=reply)
    state = {"web_results": "src", "final_report": "rep"}
    with patch.object(nodes, "get_llm", return_value=llm):
        return nodes.check_report(state)


def test_check_report_accepts_ok_verdict():
    out = _check("**VERDICT: OK**")
    assert out == {"grounded": True, "unsupported_claims": "", "check_error": ""}


def test_check_report_flags_issues():
    out = _check("VERDICT: ISSUES\n- Samsung 800 km is not in the sources")
    assert out["grounded"] is False
    assert "Samsung 800 km" in out["unsupported_claims"]
    assert out["check_error"] == ""


def test_check_report_empty_reply_is_a_failed_check_not_a_finding():
    out = _check("")
    assert out["grounded"] is False
    assert out["unsupported_claims"] == ""
    assert "empty" in out["check_error"]


def test_check_report_garbage_reply_is_a_failed_check():
    out = _check("looks fine to me")
    assert out["grounded"] is False
    assert out["unsupported_claims"] == ""
    assert "format" in out["check_error"]


def test_failed_check_triggers_one_redraft_with_feedback():
    issues = "VERDICT: ISSUES\n- claim A is unsupported"
    out, _, llm = run(["yes"], verdicts=[issues, "VERDICT: OK"])
    assert out["report_attempts"] == 2
    assert out["grounded"] is True
    drafts = [p for p in llm.prompts if "Write a short, professional research report" in p]
    assert len(drafts) == 2
    assert "claim A is unsupported" not in drafts[0]
    assert "claim A is unsupported" in drafts[1]  # second draft got the feedback


def test_redraft_is_capped_and_issues_are_reported():
    issues = "VERDICT: ISSUES\n- still wrong"
    out, _, _ = run(["yes"], verdicts=[issues, issues])
    assert out["report_attempts"] == nodes.MAX_REPORT_RETRIES + 1
    assert out["grounded"] is False
    assert "still wrong" in out["unsupported_claims"]


def test_empty_checker_reply_does_not_cause_a_pointless_redraft():
    out, _, _ = run(["yes"], verdicts=[""])
    assert out["report_attempts"] == 1          # no second draft
    assert out["grounded"] is False
    assert out["check_error"] != ""


def test_long_sources_are_truncated():
    tavily = MagicMock()
    tavily.search.return_value = {"results": [{"url": "https://x.com", "content": "a" * 5000}]}
    with patch.object(nodes, "get_tavily", return_value=tavily):
        out = nodes.search_web({"question": "q"})
    assert len(out["web_results"]) < nodes.MAX_SOURCE_CHARS + 100


def test_reasoning_effort_only_sent_to_gpt_oss_models(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "k")
    with patch.object(nodes, "ChatGroq") as chat_groq:
        nodes.get_llm.cache_clear()
        monkeypatch.setattr(nodes, "GROQ_MODEL", "openai/gpt-oss-20b")
        nodes.get_llm("low")
        assert chat_groq.call_args.kwargs["reasoning_effort"] == "low"

        nodes.get_llm.cache_clear()
        monkeypatch.setattr(nodes, "GROQ_MODEL", "some/other-model")
        nodes.get_llm("low")
        assert "reasoning_effort" not in chat_groq.call_args.kwargs
    nodes.get_llm.cache_clear()


def test_check_uses_low_reasoning_and_an_output_budget():
    llm = MagicMock()
    llm.invoke.return_value = MagicMock(content="VERDICT: OK")
    state = {"web_results": "src", "final_report": "rep"}
    with patch.object(nodes, "get_llm", return_value=llm) as get_llm:
        nodes.check_report(state)
    get_llm.assert_called_once_with("low", nodes.CHECK_MAX_TOKENS)


def test_get_llm_passes_max_tokens(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "k")
    with patch.object(nodes, "ChatGroq") as chat_groq:
        nodes.get_llm.cache_clear()
        nodes.get_llm("low", 2000)
        assert chat_groq.call_args.kwargs["max_tokens"] == 2000
        nodes.get_llm.cache_clear()
        nodes.get_llm("low")
        assert "max_tokens" not in chat_groq.call_args.kwargs
    nodes.get_llm.cache_clear()


def test_empty_reply_error_mentions_finish_reason():
    llm = MagicMock()
    llm.invoke.return_value = MagicMock(content="", response_metadata={"finish_reason": "length"})
    state = {"web_results": "src", "final_report": "rep"}
    with patch.object(nodes, "get_llm", return_value=llm):
        out = nodes.check_report(state)
    assert "finish_reason=length" in out["check_error"]

def test_report_flagged_when_cut_off():
    llm = MagicMock()
    llm.invoke.return_value = MagicMock(content="partial", response_metadata={"finish_reason": "length"})
    state = {"question": "q", "web_results": "src", "results_ok": True}
    with patch.object(nodes, "get_llm", return_value=llm) as get_llm:
        out = nodes.generate_report(state)
    assert out["report_truncated"] is True
    get_llm.assert_called_once_with("low", nodes.REPORT_MAX_TOKENS)


def test_report_not_flagged_when_finished_normally():
    llm = MagicMock()
    llm.invoke.return_value = MagicMock(content="done", response_metadata={"finish_reason": "stop"})
    state = {"question": "q", "web_results": "src", "results_ok": True}
    with patch.object(nodes, "get_llm", return_value=llm):
        out = nodes.generate_report(state)
    assert out["report_truncated"] is False