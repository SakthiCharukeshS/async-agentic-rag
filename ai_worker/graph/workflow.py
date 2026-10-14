from langgraph.graph import StateGraph, END
from .state import AgentState
from .nodes import search_web, generate_report

# 1. Initialize State
workflow = StateGraph(AgentState)

# 2. Add Nodes
workflow.add_node("search_web", search_web)
workflow.add_node("generate_report", generate_report)

# 3. Connect the Flow
workflow.set_entry_point("search_web")
workflow.add_edge("search_web", "generate_report")
workflow.add_edge("generate_report", END)

# 4. Compile it into an app
app = workflow.compile()