from models.chapters import Chapter


def get_chapter_from_title(title: str) -> Chapter:
    words = title.lower().split()
    if "peru" in words:
        return Chapter.PERU
    if "america" in words:
        return Chapter.AMERICA
    if "england" in words:
        return Chapter.ENGLAND
    if "egypt" in words:
        return Chapter.EGYPT
    if "kenya" in words:
        return Chapter.KENYA
    if "china" in words:
        return Chapter.CHINA
    if "australia" in words:
        return Chapter.AUSTRALIA
    return Chapter.GLOBAL
