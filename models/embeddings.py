from langchain_huggingface import HuggingFaceEmbeddings

# paraphrase-multilingual-MiniLM-L12-v2 maps 50+ languages to the same vector space.
# French/English/etc queries will semantically match English documents.
# Dimension: 384 (same as all-MiniLM-L6-v2 — no pgvector schema change needed).
# NOTE: changing this model requires re-indexing all collections (python builder/full_volume.py etc.)
local_embeddings = HuggingFaceEmbeddings(
    model_name="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
)
