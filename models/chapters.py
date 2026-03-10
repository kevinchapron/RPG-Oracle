from enum import Enum


class Chapter(str, Enum):
    GLOBAL = "global"

    PERU = "peru"
    AMERICA = "america"
    ENGLAND = "england"
    EGYPT = "egypt"
    KENYA = "kenya"
    CHINA = "china"
    AUSTRALIA = "australia"

class SubChapter(str, Enum):
    GLOBAL = "global"

    HANDOUTS = "handouts"
    STORY = "story"
    CHARACTER_DESCRIPTION = "character_description"
    CHARACTER_AND_MONSTERS = "character_and_monsters"
    APPENDIX = "appendix"