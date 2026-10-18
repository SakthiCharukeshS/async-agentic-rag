import os
from functools import lru_cache

from langchain_groq import ChatGroq
from tavily import TavilyClient

from .state import AgentState

# llama3-8b-8192 was shut down in Aug 2025 and llama-3.1-8b-instant in Aug 2026
# (free/developer tier). Override with GROQ_MODEL in .env if this one is retired.
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")


def _require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(
            f"{name} is not set inside the container. Check that .env exists next to "
            f"docker-compose.yml and contains a line like {name}=... (underscores, no '- ')."
        )
    return value


# Lazy init: clients are created on first use, NOT at import time. A missing key now
# fails one task with a clear message instead of crashing the whole worker on startup.
@lru_cache(maxsize=1)
def get_llm() -> ChatGroq:
    return ChatGroq(model=GROQ_MODEL, api_key=_require_env("GROQ_API_KEY"), temperature=0.2)


@lru_cache(maxsize=1)
def get_tavily() -> TavilyClient:
    return TavilyClient(api_key=_require_env("TAVILY_API_KEY"))


def search_web(state: AgentState):
    print("--- NODE: SEARCHING THE WEB ---")
    response = get_tavily().search(query=state["question"], max_results=3)
    results = response.get("results", [])
    web_results = "\n\n".join(f"Source: {r['url']}\n{r['content']}" for r in results)
    return {"web_results": web_results}


def generate_report(state: AgentState):
    print("--- NODE: GENERATING AI REPORT ---")
    prompt = (
        f"Write a short, professional research report on: {state['question']}\n\n"
        f"Use only this factual data, and cite the source URLs you rely on:\n"
        f"{state['web_results']}"
    )
    response = get_llm().invoke(prompt)
    return {"final_report": response.content}

def grade_results(state: AgentState):
    """Skeleton for the self-correction loop: are the web results good enough?
    Not wired into the graph yet."""
    print("--- NODE: GRADING SEARCH RESULTS ---")
    prompt = (
        f"Question: {state['question']}\n\nSearch results:\n{state['web_results']}\n\n"
        "Do these results contain enough relevant information to answer the question? "
        "Reply with only 'yes' or 'no'."
    )
    answer = get_llm().invoke(prompt).content.strip().lower()
    return {"results_ok": answer.startswith("yes")}
