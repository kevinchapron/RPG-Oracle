from collections import defaultdict
from copy import copy
from email.policy import default

from langchain_core.documents import Document
from langchain_postgres import PGVector
from langchain_text_splitters import RecursiveCharacterTextSplitter

from builder.chapter_distinction import get_chapter_from_title
from builder.metadata import build_metadata
from builder.pdf_reader import read_pdf_md
from models.chapters import SubChapter
from models.embeddings import local_embeddings


class FullVolume:
    def __init__(self, md_text):
        self.md_text = md_text
        self.lines = md_text.splitlines()

        self.next_line_id = 1
        self.index = {}
        self.data = defaultdict(list)
        self.data_ready = {}

        self.load_index()
        self.split_story()
        self.ingest()

    def load_index(self):
        table_content = []
        content_enabled = False
        for line in self.lines:
            if line == "#### TABLE OF CONTENTS":
                content_enabled = True
                continue
            if line == "#### INTRODUCTION":
                break
            if content_enabled:
                table_content.append(line)
        formatted_table_content = []
        for line in table_content:
            if line == "":
                continue
            content = line.split('\x08')[0].strip()
            chapter = content.startswith("**")
            if chapter:
                content = content.replace("**", "").strip()
            formatted_table_content.append((chapter,content,))
        last_chapter = None
        for i, (chapter, content) in enumerate(formatted_table_content):
            if chapter:
                last_chapter = content
                self.index[last_chapter.upper()] = {}
                continue
            self.index[last_chapter.upper()][content.upper()] = 0
        for chapter in self.index:
            if self.index[chapter] == {}:
                self.index[chapter] = 0

        last_target = self.index
        for i in range(0, len(self.lines)):
            line = self.lines[i]
            line = line.replace("**", "").replace("#", "").strip()
            if len(line) == 0:
                continue
            if line.upper().strip() in last_target:
                if isinstance(last_target[line.upper().strip()], dict):
                    last_target = last_target[line.upper().strip()]
                else:
                    last_target[line.upper().strip()] = i
                    finished = True
                    for v in last_target.values():
                        if v == 0:
                            finished = False
                            break
                    if finished:
                        last_target = self.index
                continue

        print("Table of contents loaded.")

    def _flatten_dict(self, d: dict):
        items = []
        for k, v in d.items():
            if isinstance(v, dict):
                items.extend(self._flatten_dict(v))
            else:
                items.append(v)
        return items

    def _recursively_get_chapter_lines(self, chapter_dict: dict, lines: list, all_indices: list, output: dict):
        for (k, v) in chapter_dict.items():
            if isinstance(v, dict):
                self._recursively_get_chapter_lines(v, lines, all_indices, output[k])
            else:
                start_index = v
                end_index = min(len(lines), all_indices[self.next_line_id + 1] if self.next_line_id + 1 < len(all_indices) else len(lines))
                target_lines = lines[start_index:end_index]
                output[k] = "\n".join(target_lines)
                self.next_line_id += 1

    def classify_subchapter(self, title: str) -> SubChapter:
        if "appendix" in title.lower():
            return SubChapter.APPENDIX
        if "monster" in title.lower():
            return SubChapter.CHARACTER_AND_MONSTERS
        if "character" in title.lower() or "personae" in title.lower():
            return SubChapter.CHARACTER_DESCRIPTION
        return SubChapter.STORY

    def add_data(self, data: str, metadata: dict):
        self.data[metadata["subchapter"]].append(Document(page_content=data, metadata=metadata))

    def split_story(self):
        all_indices = self._flatten_dict(self.index)
        output = copy(self.index)
        self._recursively_get_chapter_lines(self.index, self.lines, all_indices, output)

        for chapter in self.index:
            real_chapter = get_chapter_from_title(chapter)
            if isinstance(self.index[chapter], dict):
                for subchapter in self.index[chapter]:
                    subchapter_classification = self.classify_subchapter(subchapter)
                    self.add_data(self.index[chapter][subchapter], build_metadata(
                        source=chapter + " - " + subchapter,
                        chapter=real_chapter,
                        subchapter=subchapter_classification,
                    ))

    def ingest(self):
        text_splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
            chunk_size=250, chunk_overlap=50
        )
        doc_by_category = {}
        for category in self.data:
            doc_by_category[category] = text_splitter.split_documents(self.data[category])
        self.data_ready = doc_by_category
        print("Full volume split into documents.")

if __name__ == "__main__":
    md_text = read_pdf_md("C:/Users/kevin/OneDrive/Documents/Jeux/Call of Cthulhu/Masks of Nyarlathotep/Masks of Nyarlathotep - Volume 1.pdf")
    full_volume = FullVolume(md_text)
    print("Full volume loaded.")