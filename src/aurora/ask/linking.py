"""Find the stored values a question mentions, before the model sees it.

"Bursa mağazasının" contains the branch "Bursa Mağaza"; "düğün" is the event kind "dugun". A small
model often puts such a value under the wrong dimension or drops it. Looking it up in the data is
exact, so the lookup runs first and its findings are given to the model, and used to mend its plan.
"""

import re
import sqlite3
from dataclasses import dataclass

from aurora.ask.catalog import DIMENSIONS

_FOLD = str.maketrans("ıİşŞğĞüÜöÖçÇâÂîÎûÛ", "iissgguuooccaaiiuu")
MONTHS = (
    "ocak",
    "subat",
    "mart",
    "nisan",
    "mayis",
    "haziran",
    "temmuz",
    "agustos",
    "eylul",
    "ekim",
    "kasim",
    "aralik",
)


@dataclass(frozen=True)
class Mention:
    dimension: str
    value: str


def fold(text: str) -> str:
    """Lower-case, with Turkish letters flattened, so 'Bursa mağaza' finds 'Bursa Mağaza'."""
    return text.translate(_FOLD).casefold().strip()


def mentions(db: sqlite3.Connection, question: str) -> list[Mention]:
    """Stored values that appear in the question, the longest reading of each stretch of text."""
    text = fold(question)
    found: list[tuple[int, int, Mention]] = []
    for dimension in DIMENSIONS.values():
        if dimension.values is None:
            continue
        for (value,) in db.execute(dimension.values):
            for match in re.finditer(rf"(?<![a-z0-9]){re.escape(fold(value))}", text):
                found.append((match.start(), match.end(), Mention(dimension.name, value)))
    # "Bursa" inside "Bursa Mağaza" is the branch, not also the city.
    kept = [
        mention
        for start, end, mention in found
        if not any(s <= start and end <= e and (e - s) > (end - start) for s, e, _ in found)
    ]
    return list(dict.fromkeys(kept))


def names_month(question: str, month: int) -> bool:
    """Whether the question really names this month, in words or as '11. ay'."""
    text = fold(question)
    return MONTHS[month - 1] in text or bool(re.search(rf"\b{month}\. ?ay", text))


_WRITE_STEMS = ("sil", "guncelle", "degistir", "duzelt", "kaydet", "ekle", "olustur", "kaldir")
_REQUEST_ENDINGS = (
    "",
    "r",
    "in",
    "yin",
    "iniz",
    "sin",
    "elim",
    "yelim",
    "alim",
    "er",
    "ir",
    "ebilir",
)
_WRITE_WORDS = {stem + ending for stem in _WRITE_STEMS for ending in _REQUEST_ENDINGS} | {"yap"}


def asks_to_change(question: str) -> bool:
    """A blunt first check for 'delete this', 'make the price 1700'.

    The database is opened read-only, so nothing can be changed whatever this misses. The point is
    to say so, instead of answering some other question the model found nearby.
    """
    words = re.findall(r"[a-z]+", fold(question))
    pairs = zip(words, words[1:], strict=False)
    return bool(_WRITE_WORDS & set(words)) or ("iptal", "et") in pairs
