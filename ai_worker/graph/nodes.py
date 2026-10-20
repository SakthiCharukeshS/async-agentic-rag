import os
from functools import lru_cache

from langchain_groq import ChatGroq
from tavily import TavilyClient

from .state import AgentState

# llama3-8b-8192 was shut down in Aug 2025 and llama-3.1-8b-instant in Aug 2026
# (free/developer tier). Override with GROQ_MODEL in .env if this one is retired.
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")

MAX_RETRIES = 2  # how many times we may rewrite the query before giving up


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
    query = state.get("search_query") or state["question"]
    print(f"--- NODE: SEARCHING THE WEB: {query!r} ---")
    response = get_tavily().search(query=query, max_results=5)
    results = response.get("results", [])
    web_results = "\n\n".join(f"Source: {r['url']}\n{r['content']}" for r in results)
    return {"web_results": web_results, "search_query": query}


def grade_results(state: AgentState):
    """Ask the LLM whether the search results are good enough to answer the question."""
    print("--- NODE: GRADING SEARCH RESULTS ---")
    if not state.get("web_results", "").strip():
        return {"results_ok": False}  # nothing came back, no need to ask the LLM
    prompt = (
        f"Question: {state['question']}\n\nSearch results:\n{state['web_results']}\n\n"
        "Do these results contain enough relevant, specific information to answer the "
        "question? Reply with only 'yes' or 'no'."
    )
    answer = get_llm().invoke(prompt).content.strip().lower()
    return {"results_ok": answer.startswith("yes")}


def rewrite_query(state: AgentState):
    """Write a better search query after a weak result, and count the retry."""
    print("--- NODE: REWRITING SEARCH QUERY ---")
    prompt = (
        f"The question is: {state['question']}\n"
        f"This search query gave weak results: {state.get('search_query', state['question'])}\n"
        "Write one better web search query (different keywords, more specific). "
        "Reply with only the query text."
    )
    new_query = get_llm().invoke(prompt).content.strip().strip('"')
    return {"search_query": new_query, "retries": state.get("retries", 0) + 1}


def generate_report(state: AgentState):
    print("--- NODE: GENERATING AI REPORT ---")
    caveat = ""
    if not state.get("results_ok"):
        caveat = (
            "\nThe search results may be incomplete. Say clearly what could not be "
            "confirmed from the sources.\n"
        )
    prompt = (
        f"Write a short, professional research report answering: {state['question']}\n\n"
        "Rules:\n"
        "- Use ONLY the sources below. Do not add facts from memory.\n"
        "- Do not invent an author, audience, or date.\n"
        "- If sources disagree or a detail is missing, say so instead of guessing.\n"
        "- Cite the source URL next to each claim.\n"
        f"{caveat}\n"
        f"Sources:\n{state['web_results']}"
    )
    response = get_llm().invoke(prompt)
    return {"final_report": response.content}