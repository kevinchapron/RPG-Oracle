from models.graphs.state import GraphState
from models.llm import agent_runnable


def main_agent(state: GraphState):
    """
    Main agent that processes the graph state.

    Args:
        state (dict): The current state of the graph.

    Returns:
        str: The result of the agent's processing.
    """
    # Example processing logic
    response = agent_runnable.invoke(state)
    return {
        "response": response
    }

