import os
from functools import lru_cache

from langchain_groq import ChatGroq
from tavily import TavilyClient

from .state import AgentState

# llama3-8b-8192 was shut down in Aug 2025 and llama-3.1-8b-instant in Aug 2026
# (free/developer tier). Override with GROQ_MODEL in .env if this one is retired.
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")

MAX_RETRIES = 2          # how many times we may rewrite the query before giving up
MAX_REPORT_RETRIES = 1   # how many times we may rewrite the report after a failed fact-check
REPORT_MAX_TOKENS = 3000  # output budget for writing a report (reasoning tokens count too)
CHECK_MAX_TOKENS = 2000   # output budget for the fact-check
MAX_SOURCE_CHARS = 1000   # per search result; keeps prompts small (Groq free tier: 8K tokens/min)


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
@lru_cache(maxsize=4)
def get_llm(reasoning_effort: str = "", max_tokens: int = 0) -> ChatGroq:
    """reasoning_effort ("low"/"medium"/"high") only applies to gpt-oss models. Low effort
    uses far fewer tokens. max_tokens caps the output (0 = provider default)."""
    kwargs = {}
    if reasoning_effort and GROQ_MODEL.startswith("openai/gpt-oss"):
        kwargs["reasoning_effort"] = reasoning_effort
    if max_tokens:
        kwargs["max_tokens"] = max_tokens
    return ChatGroq(
        model=GROQ_MODEL, api_key=_require_env("GROQ_API_KEY"), temperature=0.2, **kwargs
    )


@lru_cache(maxsize=1)
def get_tavily() -> TavilyClient:
    return TavilyClient(api_key=_require_env("TAVILY_API_KEY"))


def search_web(state: AgentState):
    query = state.get("search_query") or state["question"]
    print(f"--- NODE: SEARCHING THE WEB: {query!r} ---")
    response = get_tavily().search(query=query, max_results=5)
    results = response.get("results", [])
    web_results = "\n\n".join(
        f"Source: {r['url']}\n{r['content'][:MAX_SOURCE_CHARS]}" for r in results
    )
    tried = list(state.get("queries_tried", []))
    if query not in tried:
        tried.append(query)
    return {
        "web_results": web_results,
        "sources": [r["url"] for r in results],
        "search_query": query,
        "queries_tried": tried,
    }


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
    answer = get_llm("low").invoke(prompt).content.strip().lower()
    return {"results_ok": answer.startswith("yes")}


def rewrite_query(state: AgentState):
    """Write a clearly different search query after a weak result, and count the retry."""
    print("--- NODE: REWRITING SEARCH QUERY ---")
    tried = state.get("queries_tried") or [state.get("search_query", state["question"])]
    tried_text = "\n".join(f"- {q}" for q in tried)
    prompt = (
        f"The question is: {state['question']}\n"
        f"These search queries already gave weak results:\n{tried_text}\n"
        "Write ONE new web search query that is clearly different from all of them: "
        "use different keywords, a different angle (for example an official source, an "
        "organisation name, or an alternative spelling), or a broader or narrower scope. "
        "Reply with only the query text."
    )
    new_query = get_llm("low").invoke(prompt).content.strip().strip('"')
    return {"search_query": new_query, "retries": state.get("retries", 0) + 1}


def generate_report(state: AgentState):
    print("--- NODE: GENERATING AI REPORT ---")
    caveat = ""
    if not state.get("results_ok"):
        caveat = (
            "\nThe search results may be incomplete. Say clearly what could not be "
            "confirmed from the sources.\n"
        )
    feedback = ""
    if state.get("unsupported_claims"):
        feedback = (
            "\nA fact-check of your previous draft found the problems below. Remove or "
            "correct them, and do not repeat them:\n"
            f"{state['unsupported_claims']}\n"
        )
    prompt = (
        f"Write a short, professional research report answering: {state['question']}\n\n"
        "Rules:\n"
        "- Use ONLY the sources below. Do not add facts from memory.\n"
        "- Do not invent an author, audience, or date.\n"
        "- Attribute each figure to the source it appears in. Never combine figures from "
        "different sources into one claim.\n"
        "- If sources disagree or a detail is missing, say so instead of guessing.\n"
        "- If two figures conflict, point out the conflict.\n"
        "- Cite the source URL next to each claim.\n"
        "- Keep it concise and finish every sentence.\n"
        f"{caveat}{feedback}\n"
        f"Sources:\n{state['web_results']}"
    )
    response = get_llm("low", REPORT_MAX_TOKENS).invoke(prompt)
    meta = getattr(response, "response_metadata", None) or {}
    finish_reason = meta.get("finish_reason")
    print(f"--- REPORT FINISH_REASON: {finish_reason} ---")
    return {
        "final_report": response.content,
        "report_attempts": state.get("report_attempts", 0) + 1,
        "report_truncated": finish_reason == "length",
    }


def check_report(state: AgentState):
    """Fact-check the report against the sources it was written from."""
    print("--- NODE: CHECKING REPORT AGAINST SOURCES ---")
    prompt = (
        "You are a strict but fair fact-checker.\n\n"
        f"Sources:\n{state['web_results']}\n\n"
        f"Report:\n{state['final_report']}\n\n"
        "Check every factual claim in the report against the sources. Flag a claim only if "
        "the sources contradict it, or contain nothing that supports it. Also flag a figure "
        "that is attributed to the wrong source, and figures in the report that conflict "
        "with each other. Do NOT flag reasonable paraphrasing or summarising. Keep each "
        "issue to one short line.\n"
        "Reply in exactly this format. If everything is supported:\n"
        "VERDICT: OK\n"
        "Otherwise:\n"
        "VERDICT: ISSUES\n"
        "- <each unsupported or conflicting claim, one per line>"
    )
    response = get_llm("low", CHECK_MAX_TOKENS).invoke(prompt)
    reply = (response.content or "").strip()
    meta = getattr(response, "response_metadata", None) or {}
    print(f"--- CHECKER REPLY (finish_reason={meta.get('finish_reason')}): {reply[:300]!r} ---")

    first_line = reply.splitlines()[0].upper() if reply else ""
    if "VERDICT: OK" in first_line:
        return {"grounded": True, "unsupported_claims": "", "check_error": ""}
    if "VERDICT: ISSUES" in reply.upper():
        return {"grounded": False, "unsupported_claims": reply, "check_error": ""}
    # No usable verdict: do NOT pretend we found problems. Say the check failed.
    if reply:
        error = "fact-check reply was not in the expected format"
    else:
        error = f"fact-check reply was empty (finish_reason={meta.get('finish_reason')})"
    return {"grounded": False, "unsupported_claims": "", "check_error": error}