import asyncio
import json
import logging
import time

from langgraph.constants import END, START
from langgraph.graph import StateGraph

from models.chapters import SubChapter, Chapter
from models.graphs.keys import MASKS_AGENT_ENDPOINT, RETRIEVER_AGENT_ENDPOINT, RETRIEVER_CLASSIFY_SUBCHAPTERS, EXTRACT_KEYWORDS, TRANSLATE_QUERY
from models.graphs.state import GraphState
from models.retrievers import get_retriever_tools, retriever_map
from langchain_core.messages import AIMessage
from models.llm import small_llm

logger = logging.getLogger("masks")


async def translate_query(state: GraphState) -> dict:
    """
    Translate the user query to English for retrieval.
    If query is already English (or translation fails), query_en == input.
    Runs in parallel with classify_query_with_llm and extract_keywords.
    """
    t0 = time.time()
    query = state.get("input", "")
    language = state.get("language", "en") or "en"

    if language == "en":
        logger.info("[TRANSLATE] query already English, skipping")
        return {"query_en": query}

    prompt = (
        "Translate the following text to English. "
        "Output ONLY the English translation, nothing else.\n"
        f"Text: {query}\n"
        "Translation:"
    )
    try:
        resp = await small_llm.ainvoke(prompt)
        query_en = resp.content.strip()
        # If LLM echoes back non-English, fall back to original
        if not query_en or len(query_en) < 3:
            query_en = query
        logger.info("[TRANSLATE] %r → %r  (%.2fs)", query[:60], query_en[:60], time.time() - t0)
    except Exception as e:
        logger.warning("[TRANSLATE] failed: %s — using original", e)
        query_en = query

    return {"query_en": query_en}


async def classify_query_with_llm(state: GraphState):
    t0 = time.time()
    # Use English translation for classification if available
    query = state.get("query_en") or state.get("input", "")
    subchapter_values = [sc.value for sc in SubChapter if sc != SubChapter.GLOBAL]
    cats = ", ".join(subchapter_values)
    prompt = (
        f"Classify this RPG query into one or more of these categories: {cats}\n"
        f"Query: {query}\n"
        f'Reply with ONLY a JSON array, nothing else. e.g. ["story"] or ["story","handouts"].'
    )
    logger.info("[CLASSIFY] Calling LLM...")
    llm_response = await small_llm.ainvoke(prompt)
    logger.info("[CLASSIFY] LLM done in %.2fs  raw=%r", time.time() - t0, llm_response.content[:80])
    raw = llm_response.content.strip()
    start = raw.find("[")
    end = raw.rfind("]")
    if start != -1 and end != -1:
        raw = raw[start:end + 1]
    try:
        subchapters = json.loads(raw)
        subchapters = [s for s in subchapters if s in subchapter_values]
        if not subchapters:
            subchapters = [SubChapter.STORY.value]
    except Exception:
        subchapters = [SubChapter.STORY.value]

    logger.info("[CLASSIFY] Result: %s  total=%.2fs", subchapters, time.time() - t0)
    return {"subchapters": subchapters}


async def extract_keywords(state: GraphState):
    """
    Extracts named entities and proper nouns from the query for BM25 lexical search.
    Examples: NPC names, location names, item names, ship names, cult names.
    These short, precise terms are what BM25 excels at matching exactly.
    Uses the English translation so BM25 (English FTS) can match campaign documents.
    """
    t0 = time.time()
    # Use English translation for BM25 keyword extraction
    query = state.get("query_en") or state.get("input", "")
    prompt = (
        "List only the proper nouns and named entities in this RPG query.\n"
        "Rules: output ONLY the words themselves, space-separated, nothing else.\n"
        "No sentences, no explanation, no punctuation, no numbering.\n"
        "Example input: Who is Nitocris and how is she coming back?\n"
        "Example output: Nitocris\n"
        f"Query: {query}\n"
        "Output:"
    )
    llm_response = await small_llm.ainvoke(prompt)
    raw = llm_response.content.strip()
    # Keep only single capitalised or all-caps tokens; strip punctuation
    import re
    tokens = re.split(r'[\s,;:.\-/]+', raw)
    keywords = [
        t for t in tokens
        if len(t) > 2
        and re.match(r'^[A-Z][a-zA-Z]*$|^[A-Z]{2,}$', t)
    ]
    # Deduplicate while preserving order
    seen: set[str] = set()
    keywords = [k for k in keywords if not (k in seen or seen.add(k))]  # type: ignore[func-returns-value]
    logger.info("[KEYWORDS] %r → %s  (%.2fs)", query[:60], keywords, time.time() - t0)
    return {"keywords": keywords}


# Agent that retrieves relevant documents for the given chapter and input, filtered by subchapters
async def retriever_agent(state: GraphState):
    t0 = time.time()
    retrievers = get_retriever_tools()
    chapter = state.get("chapter", Chapter.GLOBAL.value)
    # Use English translation for retrieval (dense + BM25 both work on English documents)
    query = state.get("query_en") or state.get("input", "")
    original_query = state.get("input", "")
    subchapters = state.get("subchapters", [SubChapter.STORY.value])
    keywords = state.get("keywords", [])
    bm25_q = " ".join(keywords) if keywords else query
    logger.info("[RETRIEVER] chapter=%s  subchapters=%s  query_en=%r  bm25_q=%r",
                chapter, subchapters, query[:60], bm25_q[:60])

    matching_tools = []
    for tool in retrievers:
        for subchapter in subchapters:
            if subchapter in tool.name and (chapter.name.lower() in tool.name or "global" in tool.name):
                matching_tools.append(tool)
                logger.info("[RETRIEVER] Matched tool: %s", tool.name)

    if not matching_tools:
        logger.warning("[RETRIEVER] No tools matched!")
        return {"response": f"No retriever found for chapter: {chapter} and subchapters: {subchapters}"}

    loop = asyncio.get_event_loop()
    docs = []
    for tool in matching_tools:
        t1 = time.time()
        logger.info("[RETRIEVER] Invoking tool: %s  bm25_q=%r", tool.name, bm25_q[:60])

        # Look up the HybridRetriever for this tool and inject the keyword query
        hybrid = retriever_map.get(tool.name)
        if hybrid and hasattr(hybrid, "with_bm25"):
            patched = hybrid.with_bm25(bm25_q)
            result = await loop.run_in_executor(None, lambda p=patched: p.invoke(query))
        else:
            result = await loop.run_in_executor(None, lambda t=tool: t.invoke({"query": query}))

        logger.info("[RETRIEVER] Tool %s done in %.2fs  result_type=%s  len=%s",
                    tool.name, time.time() - t1,
                    type(result).__name__,
                    len(result) if hasattr(result, '__len__') else '?')
        docs.append(result)

    logger.info("[RETRIEVER] All tools done in %.2fs  total_entries=%d", time.time() - t0, len(docs))
    return {"response": docs}

MASKS_SYSTEM_PROMPT = """You are an expert Keeper assistant for the *Masks of Nyarlathotep* campaign (Call of Cthulhu RPG).
Your role is to help the Keeper run the campaign accurately. You ONLY speak from the retrieved documents.

## ══ ABSOLUTE RULES — NEVER BREAK THESE ══

1. **Only facts explicitly stated in the retrieved documents may be presented as facts.**
2. **If the retrieved documents do not answer the question, say so directly:**
   > "The retrieved documents do not contain information about this. Try rephrasing or checking a different chapter."
3. **NEVER invent, extrapolate, or supplement with general RPG knowledge or Lovecraft lore.**
   If you add something not in the documents, you MUST prefix it with: *(not from source documents)*
4. **NEVER write a generic "here are ways you could..." answer.** If the answer isn't in the docs, say it isn't there.
5. Quote or closely paraphrase the source. When you cite, note the document number (e.g. "Document 3").

## What you CAN do
- Explain what is explicitly in the retrieved documents.
- Synthesize across multiple retrieved documents if they all support the answer.
- Point out if a topic belongs to a different chapter and suggest querying that chapter.
- Add a short **Keeper tip** based only on what the documents suggest.

## Format
- Use **bold** for NPC names, locations, handout IDs.
- Use bullet points for stats, clue lists, items.
- Keep answers focused and concise. Do not pad with generic atmosphere.
- End with a brief *Keeper tip* if the documents suggest useful staging advice.

## How to use the retrieved documents
Treat the documents below as the ONLY source of truth. If none of them address the question,
do not attempt to answer — tell the Keeper which chapter might have the answer instead.
"""


async def masks_agent(state: GraphState):
    t0 = time.time()
    retrieved_docs = state.get("response", [])
    query = state.get("input", "")
    chapter = state.get("chapter", "unknown chapter")
    subchapters = state.get("subchapters", [])
    history = state.get("history", [])
    language = state.get("language", "en") or "en"
    logger.info("[MASKS_AGENT] Starting  docs=%d  history=%d  lang=%s  query=%r",
                len(retrieved_docs) if isinstance(retrieved_docs, list) else 1,
                len(history), language, query[:60])

    # Language instruction appended to system prompt
    lang_names = {
        "fr": "French", "es": "Spanish", "de": "German", "it": "Italian",
        "pt": "Portuguese", "ja": "Japanese", "zh": "Chinese", "nl": "Dutch",
        "pl": "Polish", "ru": "Russian",
    }
    if language != "en":
        lang_name = lang_names.get(language, language.upper())
        lang_instruction = (
            f"\n\n## Language\nThe user is writing in {lang_name}. "
            f"You MUST reply entirely in {lang_name}. "
            f"All NPC names, handout identifiers, and proper nouns may stay in their original form."
        )
    else:
        lang_instruction = ""

    # Flatten list-of-lists and extract page_content from Document objects
    flat_docs = []
    if isinstance(retrieved_docs, list):
        for item in retrieved_docs:
            if isinstance(item, list):
                for doc in item:
                    flat_docs.append(doc)
            else:
                flat_docs.append(item)

    if flat_docs:
        doc_parts = []
        for i, doc in enumerate(flat_docs):
            if hasattr(doc, "page_content"):
                content = doc.page_content
                meta = doc.metadata or {}
                cat = meta.get("subchapter", meta.get("category", ""))
                ch  = meta.get("chapter", str(chapter))
                header = f"--- Document {i+1} [chapter: {ch}, category: {cat}] ---"
            else:
                content = str(doc)
                header = f"--- Document {i+1} ---"
            doc_parts.append(f"{header}\n{content}")
        formatted_docs = "\n\n".join(doc_parts)
        logger.info("[MASKS_AGENT] Formatted %d docs, total %d chars", len(flat_docs), len(formatted_docs))
    else:
        formatted_docs = "No relevant documents were retrieved for this query."
        logger.warning("[MASKS_AGENT] No docs retrieved!")

    # Build conversation history section (skip the last human message — that's the current query)
    history_section = ""
    if len(history) > 1:
        prior = history[:-1]  # everything before the current question
        history_lines = []
        for msg in prior[-10:]:  # keep last 10 messages to avoid context overflow
            role = "Keeper" if msg.type == "human" else "Oracle"
            history_lines.append(f"{role}: {msg.content[:500]}")
        if history_lines:
            history_section = "## Conversation history\n" + "\n\n".join(history_lines) + "\n\n"

    full_prompt = (
        f"{MASKS_SYSTEM_PROMPT}{lang_instruction}\n\n"
        f"## Retrieved documents\n{formatted_docs}\n\n"
        f"{history_section}"
        f"## Keeper's question\n{query}"
    )

    logger.info("[MASKS_AGENT] Prompt built (%d chars, %d docs), streaming LLM...", len(full_prompt), len(flat_docs))
    logger.debug("[MASKS_AGENT] formatted_docs preview:\n%s", formatted_docs[:500])
    full_content = ""
    async for chunk in small_llm.astream(full_prompt):
        if hasattr(chunk, "content") and chunk.content:
            full_content += chunk.content
    logger.info("[MASKS_AGENT] LLM done in %.2fs  response=%d chars", time.time() - t0, len(full_content))
    return {
        "response": full_content,
        "history": [AIMessage(content=full_content)],
    }

subgraph_masks = StateGraph(GraphState)
subgraph_masks.add_node(TRANSLATE_QUERY, translate_query)
subgraph_masks.add_node(RETRIEVER_CLASSIFY_SUBCHAPTERS, classify_query_with_llm)
subgraph_masks.add_node(EXTRACT_KEYWORDS, extract_keywords)
subgraph_masks.add_node(RETRIEVER_AGENT_ENDPOINT, retriever_agent)
subgraph_masks.add_node(MASKS_AGENT_ENDPOINT, masks_agent)

# All three preprocessing nodes run in parallel from START
subgraph_masks.add_edge(START, TRANSLATE_QUERY)
subgraph_masks.add_edge(START, RETRIEVER_CLASSIFY_SUBCHAPTERS)
subgraph_masks.add_edge(START, EXTRACT_KEYWORDS)
# retriever_agent waits for all three to complete
subgraph_masks.add_edge(TRANSLATE_QUERY, RETRIEVER_AGENT_ENDPOINT)
subgraph_masks.add_edge(RETRIEVER_CLASSIFY_SUBCHAPTERS, RETRIEVER_AGENT_ENDPOINT)
subgraph_masks.add_edge(EXTRACT_KEYWORDS, RETRIEVER_AGENT_ENDPOINT)
subgraph_masks.add_edge(RETRIEVER_AGENT_ENDPOINT, MASKS_AGENT_ENDPOINT)
subgraph_masks.add_edge(MASKS_AGENT_ENDPOINT, END)

masks_graph = subgraph_masks.compile()