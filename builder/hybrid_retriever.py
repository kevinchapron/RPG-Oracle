"""
HybridRetriever: Dense (pgvector cosine) + BM25 (pg full-text search)
merged with Weighted Reciprocal Rank Fusion (RRF).

Dense uses the full natural-language query.
BM25 uses extracted keywords (named entities, proper nouns) for precise lexical matching.
"""
import logging
from typing import List, Optional

from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from pydantic import Field
from sqlalchemy import text
from sqlalchemy.engine import Engine

logger = logging.getLogger("hybrid")

# ---------------------------------------------------------------------------
# One-time migration
# ---------------------------------------------------------------------------

_FTS_MIGRATION = """
ALTER TABLE langchain_pg_embedding
    ADD COLUMN IF NOT EXISTS fts_doc tsvector
    GENERATED ALWAYS AS (to_tsvector('english', coalesce(document, ''))) STORED;

CREATE INDEX IF NOT EXISTS idx_lpg_embedding_fts
    ON langchain_pg_embedding USING gin(fts_doc);
"""


def apply_fts_migration(engine: Engine) -> None:
    try:
        with engine.begin() as conn:
            conn.execute(text(_FTS_MIGRATION))
        logger.info("[HYBRID] FTS migration applied.")
    except Exception as e:
        logger.warning("[HYBRID] FTS migration skipped (may already exist): %s", e)


# ---------------------------------------------------------------------------
# Weighted RRF
# ---------------------------------------------------------------------------

def _weighted_rrf(
    rankings: list[tuple[list[Document], float]],   # (docs, weight)
    k: int = 60,
) -> list[Document]:
    """
    Weighted Reciprocal Rank Fusion.
    Each ranking list has its own weight (e.g. dense=0.7, sparse=0.3).
    Returns documents sorted by fused score, deduplicated by page_content prefix.
    """
    scores: dict[str, float] = {}
    docs_by_id: dict[str, Document] = {}

    for ranked, weight in rankings:
        for rank, doc in enumerate(ranked):
            doc_id = doc.page_content[:200]
            scores[doc_id] = scores.get(doc_id, 0.0) + weight / (k + rank + 1)
            docs_by_id[doc_id] = doc

    sorted_ids = sorted(scores, key=lambda x: scores[x], reverse=True)
    logger.debug("[RRF] scores: %s", {k[:40]: round(v, 4) for k, v in
                                       sorted(scores.items(), key=lambda x: -x[1])[:5]})
    return [docs_by_id[i] for i in sorted_ids]


# ---------------------------------------------------------------------------
# BM25 via PostgreSQL FTS
# ---------------------------------------------------------------------------

def _bm25_search(
    engine: Engine,
    collection_name: str,
    chapter_filter: str,
    query: str,
    k: int,
) -> list[Document]:
    """
    Full-text search using PostgreSQL websearch_to_tsquery.
    `query` should be the extracted keyword string, e.g. "Dark Mistress Savoyard Shanghai".
    """
    if not query or not query.strip():
        return []

    sql = text("""
        SELECT
            pe.document,
            pe.cmetadata,
            ts_rank_cd(pe.fts_doc, websearch_to_tsquery('english', :query)) AS rank
        FROM langchain_pg_embedding pe
        JOIN langchain_pg_collection pc ON pc.uuid = pe.collection_id
        WHERE pc.name      = :collection
          AND (pe.cmetadata->>'chapter') = :chapter
          AND pe.fts_doc  @@ websearch_to_tsquery('english', :query)
        ORDER BY rank DESC
        LIMIT :k
    """)
    try:
        with engine.connect() as conn:
            rows = conn.execute(sql, {
                "query":      query,
                "collection": collection_name,
                "chapter":    chapter_filter,
                "k":          k,
            }).fetchall()
    except Exception as e:
        logger.warning("[BM25] query failed for %r: %s", query[:60], e)
        return []

    results = [Document(page_content=row[0], metadata=row[1] or {}) for row in rows if row[0]]
    logger.debug("[BM25] collection=%s chapter=%s query=%r → %d docs",
                 collection_name, chapter_filter, query[:60], len(results))
    return results


# ---------------------------------------------------------------------------
# HybridRetriever
# ---------------------------------------------------------------------------

class HybridRetriever(BaseRetriever):
    """
    Dense + BM25 retrieval with configurable weighted RRF.

    Parameters
    ----------
    dense_weight  : float, default 0.7  — share of RRF score given to dense results
    sparse_weight : float, default 0.3  — share given to BM25 results
    dense_k       : int, default 10     — candidates fetched from pgvector
    sparse_k      : int, default 10     — candidates fetched from BM25
    final_k       : int, default 5      — documents returned after fusion
    bm25_query    : Optional[str]       — override keyword string for BM25;
                                          falls back to the full query when None
    """
    vectorstore:    object          = Field(exclude=True)
    engine:         object          = Field(exclude=True)
    collection_name: str
    chapter_filter:  str
    dense_weight:    float          = 0.7
    sparse_weight:   float          = 0.3
    dense_k:         int            = 10
    sparse_k:        int            = 10
    final_k:         int            = 5
    bm25_query:      Optional[str]  = None   # set per-call via .with_bm25(...)

    class Config:
        arbitrary_types_allowed = True

    def with_bm25(self, keyword_query: str) -> "HybridRetriever":
        """Return a copy of this retriever with a specific BM25 keyword string."""
        return self.model_copy(update={"bm25_query": keyword_query})

    def _get_relevant_documents(self, query: str, *, run_manager=None) -> List[Document]:
        sparse_q = self.bm25_query if self.bm25_query else query

        # Dense
        dense_docs = self.vectorstore.similarity_search(
            query,
            k=self.dense_k,
            filter={"chapter": self.chapter_filter},
        )
        logger.info("[HYBRID] dense=%d  query=%r", len(dense_docs), query[:60])

        # BM25
        sparse_docs = _bm25_search(
            self.engine, self.collection_name, self.chapter_filter, sparse_q, self.sparse_k,
        )
        logger.info("[HYBRID] sparse=%d  bm25_q=%r", len(sparse_docs), sparse_q[:60])

        # Weighted RRF
        fused = _weighted_rrf([
            (dense_docs,  self.dense_weight),
            (sparse_docs, self.sparse_weight),
        ])[:self.final_k]
        logger.info("[HYBRID] fused=%d (dense_w=%.2f sparse_w=%.2f)",
                    len(fused), self.dense_weight, self.sparse_weight)
        return fused

    async def _aget_relevant_documents(self, query: str, *, run_manager=None) -> List[Document]:
        import asyncio
        return await asyncio.get_event_loop().run_in_executor(
            None, lambda: self._get_relevant_documents(query)
        )
