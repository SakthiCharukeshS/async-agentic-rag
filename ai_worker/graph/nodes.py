import os
from langchain_groq import ChatGroq
from langchain_community.tools.tavily_search import TavilySearchResults
from .state import AgentState

# Initialize Free LLM (Groq)
llm = ChatGroq(model="llama3-8b-8192", api_key=os.getenv("GROQ_API_KEY"))

# Initialize Web Search Tool
web_search_tool = TavilySearchResults(max_results=3, tavily_api_key=os.getenv("TAVILY_API_KEY"))

def search_web(state: AgentState):
    print("--- NODE: SEARCHING THE WEB ---")
    question = state["question"]
    
    # Search the web using Tavily
    docs = web_search_tool.invoke({"query": question})
    
    # Combine the search results into one big text string
    web_results = "\n\n".join([d["content"] for d in docs])
    return {"web_results": web_results}

def generate_report(state: AgentState):
    print("--- NODE: GENERATING AI REPORT ---")
    question = state["question"]
    web_results = state["web_results"]
    
    # Ask the LLM to write a report using the web data
    prompt = f"Write a short, professional research report on: {question}\n\nUse this factual data:\n{web_results}"
    response = llm.invoke(prompt)
    
    return {"final_report": response.content}