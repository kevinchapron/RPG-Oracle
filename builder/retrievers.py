import logging
import os

from langchain_core.vectorstores import VectorStore
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_postgres import PGVector
from sqlalchemy import create_engine, text

from builder.full_volume import FullVolume
from builder.handouts import load_handouts
from builder.hybrid_retriever import HybridRetriever, apply_fts_migration
from builder.pdf_reader import read_pdf_md
from models.chapters import SubChapter, Chapter

logger = logging.getLogger("retriever")

connection = os.getenv(
    "POSTGRES_CONNECTION_STRING",
    "postgresql+psycopg://langchain:langchain@localhost:6024/rpg-helper",
)

PDF_PATH = os.getenv(
    "PDF_PATH",
    "C:/Users/kevin/OneDrive/Documents/Jeux/Call of Cthulhu/Masks of Nyarlathotep/Masks of Nyarlathotep - Volume 1.pdf",
)

# ── Embedding model — must stay in sync with models/embeddings.py ──────────
# paraphrase-multilingual-MiniLM-L12-v2: 50+ languages → same 384-dim vector space.
# French/English queries match English documents without translation.
EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

logger.info("[EMBEDDINGS] Loading %s ...", EMBEDDING_MODEL)
_embeddings = HuggingFaceEmbeddings(
    model_name=EMBEDDING_MODEL,
    model_kwargs={"device": "cpu"},
    encode_kwargs={"normalize_embeddings": True, "batch_size": 32},
)
_embeddings.embed_query("warmup")
logger.info("[EMBEDDINGS] Model loaded and warmed up.")
# ────────────────────────────────────────────────────────────────────────────

full_volume: FullVolume = None

# ── Model-version migration helpers ─────────────────────────────────────────

_META_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS rpg_embedding_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

def _get_stored_model(conn) -> str | None:
    conn.execute(text(_META_TABLE_SQL))
    row = conn.execute(text("SELECT value FROM rpg_embedding_meta WHERE key='embedding_model'")).first()
    return row[0] if row else None

def _set_stored_model(conn, model: str) -> None:
    conn.execute(text(
        "INSERT INTO rpg_embedding_meta(key,value) VALUES('embedding_model',:m) "
        "ON CONFLICT(key) DO UPDATE SET value=:m"
    ), {"m": model})

def _drop_all_embeddings(conn) -> None:
    """Wipe all langchain embedding rows so they will be re-indexed."""
    conn.execute(text("DELETE FROM langchain_pg_embedding"))
    logger.info("[EMBEDDINGS] All embedding rows deleted — will re-index with new model.")

def ensure_model_version(engine) -> None:
    """If the stored model differs from EMBEDDING_MODEL, wipe embeddings and update meta."""
    with engine.begin() as conn:
        stored = _get_stored_model(conn)
        if stored is None:
            logger.info("[EMBEDDINGS] First run — recording model: %s", EMBEDDING_MODEL)
            _set_stored_model(conn, EMBEDDING_MODEL)
        elif stored != EMBEDDING_MODEL:
            logger.warning(
                "[EMBEDDINGS] Model changed: %s → %s. Wiping all embeddings for re-index.",
                stored, EMBEDDING_MODEL,
            )
            _drop_all_embeddings(conn)
            _set_stored_model(conn, EMBEDDING_MODEL)
        else:
            logger.info("[EMBEDDINGS] Model unchanged (%s). Skipping re-index.", EMBEDDING_MODEL)

# ────────────────────────────────────────────────────────────────────────────

def load_story(db: VectorStore):
    db.add_documents(full_volume.data_ready[SubChapter.STORY])

def load_characters_description(db: VectorStore):
    db.add_documents(full_volume.data_ready[SubChapter.CHARACTER_DESCRIPTION])

def load_characters_monsters(db: VectorStore):
    db.add_documents(full_volume.data_ready[SubChapter.CHARACTER_DESCRIPTION])

def load_appendices(db: VectorStore):
    db.add_documents(full_volume.data_ready[SubChapter.APPENDIX])


def get_collections():
    return [
        (str(SubChapter.HANDOUTS.value), load_handouts),
        (str(SubChapter.STORY.value), load_story),
        (str(SubChapter.CHARACTER_DESCRIPTION.value), load_characters_description),
        (str(SubChapter.CHARACTER_AND_MONSTERS.value), load_characters_monsters),
        (str(SubChapter.APPENDIX.value), load_appendices),
    ]

def get_vectorstores():
    list_chapters = [
        Chapter.PERU,
        Chapter.AMERICA,
        Chapter.ENGLAND,
        Chapter.EGYPT,
        Chapter.KENYA,
        Chapter.CHINA,
        Chapter.AUSTRALIA,
        Chapter.GLOBAL
    ]
    list_subchapters = [
        SubChapter.HANDOUTS,
        SubChapter.STORY,
        SubChapter.CHARACTER_DESCRIPTION,
        SubChapter.CHARACTER_AND_MONSTERS,
        SubChapter.APPENDIX
    ]
    vectorstore_definitions = []
    for subchapter in list_subchapters:
        for chapter in list_chapters:
            vectorstore_definitions.append((
                str(subchapter.value).lower(),
                "retrieve_{}__{}".format(str(subchapter.value).lower(), str(chapter.value).lower()),
                "Search for information related to {} in {} Chapter".format(
                    str(subchapter.value).replace("_", " ").title(), str(chapter.value).upper()),
                {"k": 5, "filter": {"chapter": str(chapter.value)}}
            ))
    return vectorstore_definitions


def get_retrievers():
    global full_volume
    embeddings = _embeddings
    engine = create_engine(url=connection)
    engine.connect()

    # Wipe embeddings if the model changed since last indexing
    ensure_model_version(engine)

    # Ensure BM25 FTS column + GIN index exist
    apply_fts_migration(engine)

    md_text = read_pdf_md(PDF_PATH)
    full_volume = FullVolume(md_text)

    vectorstores = {}
    collections = get_collections()
    for collection in collections:
        print("Processing collection:", collection[0])
        vectorstore = PGVector(
            embeddings=embeddings,
            collection_name=collection[0],
            connection=engine,
            use_jsonb=True,
        )
        with engine.begin() as conn:
            sql_query = text(
                "SELECT COUNT(pe.*) "
                "FROM langchain_pg_collection pc "
                "LEFT JOIN langchain_pg_embedding pe ON pc.uuid=pe.collection_id "
                "WHERE pc.name='{}'".format(collection[0])
            )
            res = conn.execute(sql_query).first()
            if res[0] == 0:
                collection[1](vectorstore)
        vectorstores[collection[0]] = (vectorstore, engine)

    retrievers = []
    vs = get_vectorstores()
    for v in vs:
        collection_name = v[0]
        tool_name       = v[1]
        tool_desc       = v[2]
        chapter_filter  = v[3]["filter"]["chapter"]

        vectorstore, eng = vectorstores[collection_name]

        hybrid = HybridRetriever(
            vectorstore=vectorstore,
            engine=eng,
            collection_name=collection_name,
            chapter_filter=chapter_filter,
            dense_k=8,
            sparse_k=8,
            final_k=5,
        )
        retrievers.append((hybrid, tool_name, tool_desc))

    return retrievers


full_volume: FullVolume = None

def load_story(db: VectorStore):
    db.add_documents(full_volume.data_ready[SubChapter.STORY])

def load_characters_description(db: VectorStore):
    db.add_documents(full_volume.data_ready[SubChapter.CHARACTER_DESCRIPTION])

def load_characters_monsters(db: VectorStore):
    db.add_documents(full_volume.data_ready[SubChapter.CHARACTER_DESCRIPTION])

def load_appendices(db: VectorStore):
    db.add_documents(full_volume.data_ready[SubChapter.APPENDIX])


def get_collections():
    return [
        (str(SubChapter.HANDOUTS.value), load_handouts),
        (str(SubChapter.STORY.value), load_story),
        (str(SubChapter.CHARACTER_DESCRIPTION.value), load_characters_description),
        (str(SubChapter.CHARACTER_AND_MONSTERS.value), load_characters_monsters),
        (str(SubChapter.APPENDIX.value), load_appendices),
    ]

def get_vectorstores():
    list_chapters = [
        Chapter.PERU,
        Chapter.AMERICA,
        Chapter.ENGLAND,
        Chapter.EGYPT,
        Chapter.KENYA,
        Chapter.CHINA,
        Chapter.AUSTRALIA,
        Chapter.GLOBAL
    ]
    list_subchapters = [
        SubChapter.HANDOUTS,
        SubChapter.STORY,
        SubChapter.CHARACTER_DESCRIPTION,
        SubChapter.CHARACTER_AND_MONSTERS,
        SubChapter.APPENDIX
    ]
    vectorstore_definitions = []
    for subchapter in list_subchapters:
        for chapter in list_chapters:
            vectorstore_definitions.append(
                (
                    str(subchapter.value).lower(),
                    "retrieve_{}__{}".format(str(subchapter.value).lower(), str(chapter.value).lower()),
                    "Search for information related to {} in {} Chapter".format(str(subchapter.value).replace("_", " ").title(), str(chapter.value).upper()),
                    {"k":5, "filter":{"chapter": str(chapter.value)}}
                )
            )

    return vectorstore_definitions


def get_retrievers():
    global full_volume
    embeddings = _embeddings
    engine = create_engine(url=connection)
    engine.connect()

    # Ensure BM25 FTS column + GIN index exist
    apply_fts_migration(engine)

    md_text = read_pdf_md(PDF_PATH)
    full_volume = FullVolume(md_text)

    vectorstores = {}
    collections = get_collections()
    for collection in collections:
        print("Processing collection:", collection[0])
        vectorstore = PGVector(
            embeddings=embeddings,
            collection_name=collection[0],
            connection=engine,
            use_jsonb=True,
        )
        with engine.begin() as conn:
            sql_query = text(
                "SELECT COUNT(pe.*) "
                "FROM langchain_pg_collection pc "
                "LEFT JOIN langchain_pg_embedding pe ON pc.uuid=pe.collection_id "
                "WHERE pc.name='{}'".format(collection[0])
            )
            res = conn.execute(sql_query).first()
            if res[0] == 0:
                collection[1](vectorstore)
        vectorstores[collection[0]] = (vectorstore, engine)

    retrievers = []
    vs = get_vectorstores()
    for v in vs:
        collection_name = v[0]                        # e.g. "story"
        tool_name       = v[1]                        # e.g. "retrieve_story__china"
        tool_desc       = v[2]
        chapter_filter  = v[3]["filter"]["chapter"]   # e.g. "china"

        vectorstore, eng = vectorstores[collection_name]

        hybrid = HybridRetriever(
            vectorstore=vectorstore,
            engine=eng,
            collection_name=collection_name,
            chapter_filter=chapter_filter,
            dense_k=8,
            sparse_k=8,
            final_k=5,
        )
        retrievers.append((hybrid, tool_name, tool_desc))

    return retrievers