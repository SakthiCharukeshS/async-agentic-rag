from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

import main

client = TestClient(main.app)


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_start_research_returns_task_id():
    with patch.object(main.celery_app, "send_task", return_value=MagicMock(id="abc")):
        r = client.post("/research", json={"query": "hello world"})
    assert r.status_code == 202
    assert r.json()["task_id"] == "abc"


def test_short_query_rejected():
    assert client.post("/research", json={"query": "x"}).status_code == 422


def test_failed_task_returns_error():
    fake = MagicMock(state="FAILURE", result=RuntimeError("boom"))
    with patch.object(main, "AsyncResult", return_value=fake):
        body = client.get("/status/abc").json()
    assert body["status"] == "Failed"
    assert "boom" in body["error"]


def test_completed_task_returns_structured_result():
    result = {"report": "R", "sources": ["https://x.com"], "grounded": True,
              "unsupported_claims": "", "queries_tried": ["q"]}
    fake = MagicMock(state="SUCCESS", result=result)
    with patch.object(main, "AsyncResult", return_value=fake):
        body = client.get("/status/abc").json()
    assert body["status"] == "Completed"
    assert body["result"]["report"] == "R"
    assert body["result"]["grounded"] is True
