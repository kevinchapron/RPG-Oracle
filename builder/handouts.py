import pymupdf4llm
import uuid
from tqdm import tqdm
from langchain_core.documents import Document
from langchain_core.vectorstores import VectorStore
from langchain_text_splitters import RecursiveCharacterTextSplitter

from builder.chapter_distinction import get_chapter_from_title
from builder.metadata import build_metadata
from builder.pdf_reader import read_pdf_md

URL = "C:/Users/kevin/OneDrive/Documents/Jeux/Call of Cthulhu/Masks of Nyarlathotep/Handouts - Plain Text.pdf"

def load_handouts(db: VectorStore):
    print("Loading handouts into vectorstore...")
    md_text = read_pdf_md(URL)
    documents = []
    for line in tqdm(md_text.split("\n"), desc="Processing handout lines"):
        if line.startswith("#") and "CARLYLE PAPERS" in line:
            documents.append(Document(page_content=line, metadata=build_metadata("Handout", get_chapter_from_title(line))))
            continue
        if len(documents) == 0 or len(line) == 0:
            continue
        documents[-1].page_content += "\n" + line

    text_splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
        chunk_size=100, chunk_overlap=10
    )
    doc_splits = text_splitter.split_documents(documents)

    db.add_documents(doc_splits)