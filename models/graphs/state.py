from typing import TypedDict, List, Annotated

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages

from models.chapters import Chapter, SubChapter


class GraphState(TypedDict):
    """
    Represents the state of our graph.

    Attributes:
        input: question
        history: chat history
        documents: list of documents
    """
    input: str
    query_en: str         # English translation of input, used for retrieval
    # add_messages reducer appends new messages instead of overwriting
    history: Annotated[List[BaseMessage], add_messages]
    documents: List[str]
    chapter: Chapter
    subchapters: List[SubChapter]
    keywords: List[str]   # extracted named entities for BM25
    language: str         # ISO-639-1 code detected from user query
    response: str
