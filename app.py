import asyncio
import json
import logging
import os
import time

import uvicorn
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from langchain_core.messages import HumanMessage
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from models.chapters import Chapter
from models.db import init_db, get_db, list_threads, create_thread, delete_thread, list_messages, upsert_message
from models.graphs.graph import graph
from models.graphs.state import GraphState
from models.llm import small_llm

logging.basicConfig(level=logging.DEBUG, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("sse")
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("sentence_transformers").setLevel(logging.WARNING)

app = FastAPI(title="RPG Live Guide – Masks of Nyarlathotep")

cors_origins = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:80").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup():
    init_db()
    logger.info("Database tables initialised.")


# ── Pydantic schemas ──────────────────────────────────────────────────────────

class ChatInput(BaseModel):
    user_id: str
    messages: list[str]
    thread_id: str
    chapter: Chapter


class ThreadCreate(BaseModel):
    user_id: str
    thread_id: str
    label: str
    chapter: str = "global"


class MessageOut(BaseModel):
    id: str
    role: str
    content: str
    nodes: list
    chunks: list
    cot: list = []
    created_at: str


class ThreadOut(BaseModel):
    id: str
    label: str
    chapter: str
    created_at: str
    messages: list[MessageOut] = []


# ── Thread endpoints ──────────────────────────────────────────────────────────

@app.get("/threads/{user_id}", response_model=list[ThreadOut])
def get_threads(user_id: str, db: Session = Depends(get_db)):
    rows = list_threads(db, user_id)
    result = []
    for t in rows:
        msgs = [MessageOut(
            id=m.id, role=m.role, content=m.content,
            nodes=m.nodes or [], chunks=m.chunks or [], cot=m.cot or [],
            created_at=m.created_at.isoformat()
        ) for m in t.messages]
        result.append(ThreadOut(
            id=t.id, label=t.label, chapter=t.chapter,
            created_at=t.created_at.isoformat(), messages=msgs
        ))
    return result


@app.post("/threads", response_model=ThreadOut)
def post_thread(body: ThreadCreate, db: Session = Depends(get_db)):
    t = create_thread(db, body.user_id, body.thread_id, body.label, body.chapter)
    return ThreadOut(id=t.id, label=t.label, chapter=t.chapter,
                     created_at=t.created_at.isoformat(), messages=[])


@app.delete("/threads/{user_id}/{thread_id}")
def remove_thread(user_id: str, thread_id: str, db: Session = Depends(get_db)):
    ok = delete_thread(db, thread_id, user_id)
    if not ok:
        raise HTTPException(404, "Thread not found")
    return {"ok": True}


@app.get("/threads/{user_id}/{thread_id}/messages", response_model=list[MessageOut])
def get_messages(user_id: str, thread_id: str, db: Session = Depends(get_db)):
    return [MessageOut(
        id=m.id, role=m.role, content=m.content,
        nodes=m.nodes or [], chunks=m.chunks or [], cot=m.cot or [],
        created_at=m.created_at.isoformat()
    ) for m in list_messages(db, thread_id)]


# ── CoT helpers ───────────────────────────────────────────────────────────────

_LANG_PROMPT = (
    "Detect the language of this text and reply with ONLY the ISO-639-1 code "
    "(e.g. 'en', 'fr', 'es', 'de', 'it', 'pt', 'ja', 'zh'). "
    "Text: {text}"
)

async def detect_language(query: str) -> str:
    """Return ISO-639-1 language code of the user's query (defaults to 'en')."""
    try:
        resp = await small_llm.ainvoke(_LANG_PROMPT.format(text=query[:200]))
        code = resp.content.strip().lower().split()[0][:2]
        return code if len(code) == 2 else "en"
    except Exception:
        return "en"


_COT_NODE_PROMPTS: dict[str, str] = {
    "translate_query": (
        "You are a concise narrator for an AI reasoning trace. "
        "The Oracle has just translated the Keeper's query into the tongue of the ancient documents. "
        "Write ONE atmospheric sentence (max 20 words) in the style of a Lovecraftian narrator. Do not use quotes."
    ),
    "retriever_classify_subchapters": (
        "You are a concise narrator for an AI reasoning trace. "
        "The classification step just decided to look in these campaign sections: {subchapters}. "
        "Write ONE atmospheric sentence (max 20 words) describing what the Oracle is doing, "
        "in the style of a Lovecraftian narrator. Do not use quotes."
    ),
    "extract_keywords": (
        "You are a concise narrator for an AI reasoning trace. "
        "The keyword extraction step identified these entities from the query: {keywords}. "
        "Write ONE atmospheric sentence (max 20 words) describing what the Oracle is doing, "
        "in the style of a Lovecraftian narrator. Do not use quotes."
    ),
    "retriever_agent": (
        "You are a concise narrator for an AI reasoning trace. "
        "The retrieval step found {n} relevant document chunks from the campaign archives. "
        "Write ONE atmospheric sentence (max 20 words) describing what the Oracle is doing, "
        "in the style of a Lovecraftian narrator. Do not use quotes."
    ),
    "masks_agent": (
        "You are a concise narrator for an AI reasoning trace. "
        "The Oracle has finished composing its answer ({n} characters). "
        "Write ONE atmospheric sentence (max 20 words) describing the conclusion, "
        "in the style of a Lovecraftian narrator. Do not use quotes."
    ),
}

async def generate_cot_commentary(node: str, outputs: dict) -> str:
    """Generate a short Lovecraftian commentary sentence for a completed node."""
    template = _COT_NODE_PROMPTS.get(node)
    if not template:
        return ""
    try:
        if node == "translate_query":
            prompt = template
        elif node == "retriever_classify_subchapters":
            prompt = template.format(subchapters=", ".join(outputs.get("subchapters", [])))
        elif node == "extract_keywords":
            prompt = template.format(keywords=", ".join(outputs.get("keywords", [])))
        elif node == "retriever_agent":
            prompt = template.format(n=outputs.get("chunks_retrieved", 0))
        elif node == "masks_agent":
            prompt = template.format(n=outputs.get("response_chars", 0))
        else:
            return ""
        resp = await small_llm.ainvoke(prompt)
        return resp.content.strip()
    except Exception as e:
        logger.warning("[COT_COMMENTARY] failed for %s: %s", node, e)
        return ""


# ── SSE stream ────────────────────────────────────────────────────────────────

@app.post("/stream")
async def stream_chat(input: ChatInput, db: Session = Depends(get_db)):
    import uuid as _uuid

    # Persist user message
    user_msg_id = str(_uuid.uuid4())
    upsert_message(db, user_msg_id, input.thread_id, "user",
                   input.messages[-1], [], [])

    assistant_msg_id = str(_uuid.uuid4())

    async def event_generator():
        def log_yield(evt: dict) -> dict:
            preview = evt["data"][:120] + ("…" if len(evt["data"]) > 120 else "")
            logger.info("[SSE →] event=%-30s data=%s", evt["event"], preview)
            return evt

        # Detect user language before graph starts (fast, ~1 LLM call)
        detected_lang = await detect_language(input.messages[-1])
        logger.info("[LANG] Detected: %s", detected_lang)

        # Queue used by background commentary tasks to inject SSE events
        commentary_queue: asyncio.Queue[dict | None] = asyncio.Queue()

        async def commentary_task(node: str, outputs: dict) -> None:
            text = await generate_cot_commentary(node, outputs)
            if text:
                commentary_queue.put_nowait({
                    "event": "cot_commentary",
                    "data": json.dumps({"node": node, "text": text}),
                })

        async def drain_commentary():
            """Yield any pending commentary events without blocking."""
            while not commentary_queue.empty():
                evt = commentary_queue.get_nowait()
                if evt:
                    yield log_yield(evt)

        inputs = GraphState(
            input=input.messages[-1],
            query_en=input.messages[-1],  # will be overwritten by translate_query node
            history=[HumanMessage(content=input.messages[-1])],
            documents=[],
            chapter=input.chapter,
            subchapters=[],
            keywords=[],
            language=detected_lang,
            response="",
        )
        config = {"configurable": {"thread_id": input.thread_id}}

        DISPLAY_NODES = {
            "translate_query",
            "retriever_classify_subchapters",
            "extract_keywords",
            "retriever_agent",
            "masks_agent",
        }

        node_timers:  dict[str, float] = {}
        node_inputs:  dict[str, dict]  = {}
        cot_steps:    list[dict]        = []
        emitted_nodes:      set[str]  = set()   # nodes that fired running cot_step
        emitted_done_nodes: set[str]  = set()   # nodes that fired done cot_step
        collected_nodes:  list[str] = []
        collected_chunks: list[str] = []
        final_response:   str       = ""
        total_events = 0

        # Seed CoT with the initial request
        clean_chapter = str(input.chapter)
        if "." in clean_chapter:
            clean_chapter = clean_chapter.split(".")[-1].lower()
        seed_step = {
            "node": "input", "status": "done", "inputs": {},
            "outputs": {"query": input.messages[-1], "chapter": clean_chapter},
            "elapsed": 0,
        }
        cot_steps.append(seed_step)
        yield log_yield({"event": "cot_step", "data": json.dumps(seed_step)})

        logger.info("═══ REQUEST  chapter=%s  thread=%s  lang=%s  query=%r",
                    input.chapter, input.thread_id[:8], detected_lang, input.messages[-1][:80])

        async for event in graph.astream_events(inputs, config=config, version="v2"):
            total_events += 1
            kind     = event.get("event", "")
            name     = event.get("name", "")
            metadata = event.get("metadata", {})
            lg_node  = metadata.get("langgraph_node", "")

            logger.debug("[RAW] %-30s  name=%-35s  lg_node=%s", kind, name, lg_node)

            # Drain any commentary that finished in the background
            async for evt in drain_commentary():
                yield evt

            # ── Node start ───────────────────────────────────────────────
            # Guard: only fire when the node IS the chain (name == lg_node),
            # not when a parent graph wraps it (which also fires on_chain_start)
            if kind == "on_chain_start" and lg_node in DISPLAY_NODES and name == lg_node:
                node_timers[lg_node] = time.time()
                raw_input = event.get("data", {}).get("input", {})
                if isinstance(raw_input, dict):
                    raw_chapter = str(raw_input.get("chapter", ""))
                    if "." in raw_chapter:
                        raw_chapter = raw_chapter.split(".")[-1].lower()
                    node_inputs[lg_node] = {
                        "query":       raw_input.get("input", ""),
                        "chapter":     raw_chapter,
                        "subchapters": raw_input.get("subchapters", []),
                        "keywords":    raw_input.get("keywords", []),
                    }
                logger.info("[NODE ▶] %s", lg_node)

                if lg_node not in emitted_nodes:
                    emitted_nodes.add(lg_node)
                    collected_nodes.append(lg_node)
                    yield log_yield({"event": "node_start", "data": json.dumps({"node": lg_node})})
                    step: dict = {
                        "node": lg_node, "status": "running",
                        "inputs": node_inputs.get(lg_node, {}),
                        "outputs": {}, "elapsed": 0,
                    }
                    yield log_yield({"event": "cot_step", "data": json.dumps(step)})
                continue

            # ── Node end ─────────────────────────────────────────────────
            # Same guard: only fire when the node itself ends, not its parent
            if kind == "on_chain_end" and lg_node in DISPLAY_NODES and name == lg_node:
                if lg_node in emitted_done_nodes:
                    continue
                emitted_done_nodes.add(lg_node)
                elapsed = time.time() - node_timers.get(lg_node, time.time())
                logger.info("[NODE ■] %s  %.2fs", lg_node, elapsed)
                output = event.get("data", {}).get("output", {})
                step_outputs: dict = {}

                if lg_node == "translate_query":
                    step_outputs = {"query_en": output.get("query_en", "") if isinstance(output, dict) else ""}

                elif lg_node == "retriever_classify_subchapters":
                    step_outputs = {"subchapters": output.get("subchapters", []) if isinstance(output, dict) else []}

                elif lg_node == "extract_keywords":
                    step_outputs = {"keywords": output.get("keywords", []) if isinstance(output, dict) else []}

                elif lg_node == "retriever_agent":
                    docs = output.get("response", []) if isinstance(output, dict) else []
                    chunk_summaries = []
                    if isinstance(docs, list):
                        for doc_list in docs:
                            items = doc_list if isinstance(doc_list, list) else [doc_list]
                            for doc in items:
                                text = doc.page_content if hasattr(doc, "page_content") else str(doc)
                                meta = doc.metadata if hasattr(doc, "metadata") else {}
                                collected_chunks.append(text)
                                chunk_summaries.append({
                                    "preview":  text[:200],
                                    "chapter":  meta.get("chapter", ""),
                                    "category": meta.get("subchapter", ""),
                                    "source":   meta.get("source", ""),
                                })
                    step_outputs = {"chunks_retrieved": len(chunk_summaries), "chunks": chunk_summaries}
                    logger.info("[CHUNKS] Captured %d chunks", len(collected_chunks))
                    yield log_yield({"event": "chunks", "data": json.dumps({"chunks": collected_chunks})})

                elif lg_node == "masks_agent":
                    resp = output.get("response", "") if isinstance(output, dict) else ""
                    step_outputs = {"response_chars": len(resp)}

                done_step = {
                    "node": lg_node, "status": "done",
                    "inputs": node_inputs.get(lg_node, {}),
                    "outputs": step_outputs, "elapsed": round(elapsed, 2),
                }
                cot_steps.append(done_step)
                yield log_yield({"event": "cot_step", "data": json.dumps(done_step)})

                # Fire commentary in background — never blocks the stream
                asyncio.create_task(commentary_task(lg_node, step_outputs))
                continue

            # ── Final answer ─────────────────────────────────────────────
            if kind == "on_chain_end" and name == "masks_agent" and lg_node == "masks_agent":
                fa_output = event.get("data", {}).get("output", {})
                if isinstance(fa_output, dict):
                    final = fa_output.get("response", "")
                    if final and not isinstance(final, list):
                        final_response = final
                        yield log_yield({"event": "final", "data": json.dumps({"response": final})})
                continue

            # ── Tokens ───────────────────────────────────────────────────
            if kind == "on_chat_model_stream" and lg_node == "masks_agent":
                chunk = event.get("data", {}).get("chunk")
                if chunk and hasattr(chunk, "content") and chunk.content:
                    yield log_yield({"event": "token", "data": json.dumps({"token": chunk.content})})

        # Drain any remaining commentary after graph finishes
        await asyncio.sleep(2)   # give background tasks a moment to finish
        async for evt in drain_commentary():
            yield evt

        upsert_message(db, assistant_msg_id, input.thread_id, "assistant",
                       final_response, collected_nodes, collected_chunks, cot_steps)

        logger.info("═══ DONE  total_events=%d  chunks=%d  cot_steps=%d  lang=%s",
                    total_events, len(collected_chunks), len(cot_steps), detected_lang)
        yield log_yield({"event": "done", "data": json.dumps({
            "done": True, "assistant_msg_id": assistant_msg_id, "lang": detected_lang,
        })})

    return EventSourceResponse(event_generator())


@app.get("/health")
async def health():
    return {"status": "ok"}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)