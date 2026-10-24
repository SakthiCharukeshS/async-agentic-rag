from unittest.mock import patch

import worker


def test_task_returns_structured_result():
    final_state = {
        "final_report": "REPORT",
        "sources": ["https://x.com"],
        "grounded": True,
        "unsupported_claims": "",
        "check_error": "",
        "report_truncated": False,
        "queries_tried": ["q"],
    }
    with patch.object(worker.langgraph_app, "invoke", return_value=final_state):
        out = worker.run_langgraph_agent.run("q")
    assert out["report"] == "REPORT"
    assert out["sources"] == ["https://x.com"]
    assert out["grounded"] is True
    assert out["check_error"] == ""
    assert out["queries_tried"] == ["q"]
    assert out["truncated"] is False
