import uuid

from models.chapters import Chapter, SubChapter


def build_metadata(source: str, chapter: Chapter, uuid_group: str = None, subchapter: SubChapter = None) -> dict:
    if uuid_group is None:
        uuid_group = str(uuid.uuid4())
    if subchapter is None:
        subchapter = SubChapter.GLOBAL
    return {
        "source": source,
        "group_id": uuid_group,
        "chapter": chapter,
        "subchapter": subchapter,
    }