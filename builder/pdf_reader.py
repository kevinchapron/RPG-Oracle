import os

import pymupdf4llm

DIRECTORY = "./pdf_cache/"

def read_pdf_md(url: str, with_cache: bool = True) -> str:
    if with_cache:
        output_file = url[url.rfind("/") + 1 :]
        if not os.path.exists(DIRECTORY):
            os.makedirs(DIRECTORY)
        output_path = os.path.join(DIRECTORY, output_file)+".md"
        if not os.path.exists(output_path):
            md_text = pymupdf4llm.to_markdown(url)
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(md_text)
        with open(output_path, "r", encoding="utf-8") as f:
            return f.read()
    return pymupdf4llm.to_markdown(url)
