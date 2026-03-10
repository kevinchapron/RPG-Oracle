from langgraph.constants import END, START
from langgraph.graph import StateGraph
from langgraph.checkpoint.memory import MemorySaver

from models.graphs.keys import MASKS_AGENT_ENDPOINT
from models.graphs.masks import masks_graph
from models.graphs.state import GraphState

workflow = StateGraph(GraphState)
workflow.add_node(MASKS_AGENT_ENDPOINT, masks_graph)

workflow.add_edge(START, MASKS_AGENT_ENDPOINT)
workflow.add_edge(MASKS_AGENT_ENDPOINT, END)

graph = workflow.compile(checkpointer=MemorySaver())
