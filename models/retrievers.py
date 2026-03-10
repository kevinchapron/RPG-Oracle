from langchain_core.tools import create_retriever_tool

from builder.retrievers import get_retrievers

# Each entry: (tool, hybrid_retriever_instance)
_raw = get_retrievers()
retriever_tools = [
    create_retriever_tool(
        r[0],
        r[1],
        r[2],
        document_separator="\n-----------------------------\n",
    )
    for r in _raw
]

# Map tool name → HybridRetriever so retriever_agent can inject bm25_query
retriever_map: dict = {r[1]: r[0] for r in _raw}


def get_retriever_tools():
    return retriever_tools
