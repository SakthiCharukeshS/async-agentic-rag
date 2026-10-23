import pytest

from graph import nodes


def test_missing_key_gives_clear_error(monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    nodes.get_tavily.cache_clear()
    with pytest.raises(RuntimeError, match="TAVILY_API_KEY"):
        nodes.get_tavily()

