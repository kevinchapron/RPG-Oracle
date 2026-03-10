# 🐙 RPG Live Guide — Masks of Nyarlathotep

> An AI-powered live assistant for **Keepers** running *Masks of Nyarlathotep* in **Call of Cthulhu 7th Edition**.

---

## Overview

This is a personal, exploratory project designed to help a Keeper navigate the massive *Masks of Nyarlathotep* campaign in real time during a session. The application indexes your own copy of the campaign book and lets you query it using natural language — getting contextual, chapter-aware answers without having to flip through hundreds of pages mid-game.

The goal is **not** to replace the books, but to act as a smart, always-on reference companion on the Keeper's side of the screen.

> ⚠️ **No campaign data is included in this repository.** *Masks of Nyarlathotep* is a copyrighted work published by [Chaosium](https://www.chaosium.com/). You must own a legitimate copy of the books to use this tool. Please support the creators and buy the campaign — it is one of the greatest tabletop RPG campaigns ever written.

---

## Features

- 📖 **Chapter-aware retrieval** — scope your queries to a specific chapter (Peru, England, Egypt, Kenya, China, Australia…) or query the whole campaign globally.
- 🔍 **Hybrid search** — combines dense vector similarity (pgvector) with BM25 full-text search and merges results with Weighted Reciprocal Rank Fusion (RRF) for best-of-both-worlds precision.
- 🤖 **Local LLM via Ollama** — fully offline inference using `llama3:8b`. No data is sent to the cloud.
- 🧠 **LangGraph agent** — a stateful agent graph handles query translation, keyword extraction, retrieval, and response generation.
- 💬 **Persistent threads** — conversations are stored per-user with full message history, enabling multi-turn dialogue.
- 🖥️ **Vue 3 frontend** — a clean, responsive chat interface with chain-of-thought display, chapter selector, and thread management.
- 🐳 **Fully Dockerised** — one `docker-compose up` brings up the database, the LLM service, the backend, and the frontend.

---

## Tech Stack

| Layer | Technology |
|---|---|
| **LLM runtime** | [Ollama](https://ollama.com/) (`llama3:8b`) |
| **Agent framework** | [LangChain](https://www.langchain.com/) + [LangGraph](https://langchain-ai.github.io/langgraph/) |
| **Embeddings** | `sentence-transformers` (HuggingFace) |
| **Vector store** | [pgvector](https://github.com/pgvector/pgvector) (PostgreSQL) |
| **Backend** | [FastAPI](https://fastapi.tiangolo.com/) + [SSE](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events) for streaming |
| **Frontend** | [Vue 3](https://vuejs.org/) + TypeScript + Vite |
| **PDF ingestion** | [PyMuPDF4LLM](https://pymupdf.readthedocs.io/en/latest/pymupdf4llm/) |
| **Infrastructure** | Docker + Docker Compose |

---

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                        Frontend (Vue 3)                 │
│  Chapter Selector · Chat View · Thread Sidebar · CoT    │
└───────────────────────────┬─────────────────────────────┘
                            │ SSE / REST
┌───────────────────────────▼─────────────────────────────┐
│                     Backend (FastAPI)                   │
│                                                         │
│  ┌───────────────────────────────────────────────────┐  │
│  │              LangGraph Agent Graph                │  │
│  │  detect language → translate → extract keywords   │  │
│  │       → hybrid retrieval → generate answer        │  │
│  └───────────────────────────────────────────────────┘  │
│                                                         │
│  ┌─────────────────┐    ┌──────────────────────────┐    │
│  │    pgvector     │    │      Ollama (llama3:8b)  │    │
│  │  (dense + BM25) │    │     local inference      │    │
│  └─────────────────┘    └──────────────────────────┘    │
└─────────────────────────────────────────────────────────┘
```

---

## Prerequisites

- [Docker](https://www.docker.com/) & Docker Compose
- An **NVIDIA GPU** is strongly recommended for acceptable inference speed (CPU-only is possible but slow)
- Your own legitimate PDF copy of **Masks of Nyarlathotep**

---

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/your-username/rpg-live-guide.git
cd rpg-live-guide
```

### 2. Configure environment variables

Create a `.env` file at the project root:

```env
POSTGRES_USER=rpg
POSTGRES_PASSWORD=changeme
POSTGRES_DB=rpgdb

# Absolute path to the folder that contains your PDF(s) on the host machine
PDF_HOST_PATH=/path/to/your/pdf/folder
```

### 3. Start the stack

```bash
docker compose up --build
```

This will:
1. Start a **PostgreSQL + pgvector** database
2. Pull and start **Ollama**, and automatically download `llama3:8b`
3. Build and start the **FastAPI backend**
4. Build and start the **Vue 3 frontend**

> ⏳ The first startup can take a while — Ollama needs to download the model (~4 GB).

### 4. Ingest the PDF

Once the stack is running, trigger the ingestion pipeline from inside the backend container:

```bash
docker exec -it rpg-backend python -m builder.full_volume
```

This parses the PDF, chunks it by chapter and sub-chapter, generates embeddings, and stores everything in pgvector.

### 5. Open the app

Navigate to [http://localhost](http://localhost) in your browser.

![img.png](img.png)

---

## Usage

1. **Select a chapter** in the left sidebar to scope your queries (or leave it on *Global* to search the entire campaign).
2. **Type your question** in natural language — in English or French, the agent will handle translation automatically.
3. Read the answer in the chat. Use the **chain-of-thought toggle** to inspect the agent's reasoning and the retrieved source passages.
4. **Create multiple threads** to organise queries by session or topic.

---

## Project Structure

```
rpg-live-guide/
├── app.py                  # FastAPI application & API endpoints
├── builder/                # PDF ingestion & indexing pipeline
│   ├── pdf_reader.py       # PDF → Markdown conversion
│   ├── chapter_distinction.py
│   ├── full_volume.py      # Main ingestion entry point
│   ├── handouts.py
│   ├── hybrid_retriever.py # Dense + BM25 hybrid search
│   ├── metadata.py
│   └── retrievers.py
├── models/
│   ├── chapters.py         # Chapter/SubChapter enums
│   ├── db.py               # SQLAlchemy models & helpers
│   ├── embeddings.py       # Embedding model setup
│   ├── llm.py              # Ollama LLM setup
│   ├── retrievers.py       # Retriever factories
│   └── graphs/
│       ├── graph.py        # LangGraph workflow definition
│       ├── masks.py        # Masks-specific agent subgraph
│       ├── state.py        # GraphState TypedDict
│       └── keys.py         # Node name constants
├── frontend/               # Vue 3 + TypeScript SPA
│   └── src/
│       ├── components/     # ChatView, Sidebar, ChapterSelector…
│       └── composables/    # useChat, useThreads
├── docker-compose.yml
├── Dockerfile
└── requirements.txt
```

---

## Disclaimer

This project is a **personal tool** for private use only.

- It does **not** redistribute any copyrighted content from *Masks of Nyarlathotep* or any other Chaosium publication.
- *Call of Cthulhu* and *Masks of Nyarlathotep* are registered trademarks of **Chaosium Inc.** All rights reserved.
- This project is not affiliated with, endorsed by, or sponsored by Chaosium Inc.

If you enjoy *Masks of Nyarlathotep*, please [buy it from Chaosium](https://www.chaosium.com/masks-of-nyarlathotep-hardcover/).

---

## License

This project is released under the **MIT License**. See [LICENSE](./LICENSE) for details.

