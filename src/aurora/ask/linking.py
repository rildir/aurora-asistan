"""Find the stored values a question mentions, before the model sees it.

"Bursa mağazasının" contains the branch "Bursa Mağaza"; "düğün" is the event kind "dugun". A small
model often puts such a value under the wrong dimension or drops it. Looking it up in the data is
exact, so the lookup runs first and its findings are given to the model, and used to mend its plan.
"""

import re
import sqlite3
from dataclasses import dataclass

from aurora.ask.catalog import DIMENSIONS
from aurora.ask.plan import Period, PeriodKind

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


_PHRASES: tuple[tuple[str, PeriodKind], ...] = (
    (r"\bbu ay", "bu_ay"),
    (r"\bgecen ay", "gecen_ay"),
    (r"\bbu (yil|sene)", "bu_yil"),
    (r"\bson (7|yedi) gun|\bson (bir )?hafta", "son_7_gun"),
    (r"\bson (30|otuz) gun|\bson bir ay", "son_30_gun"),
)


def period_in(question: str) -> Period | None:
    """The period the question states in so many words, or None if it states none.

    These phrases are a short closed list, so reading them is a lookup, not a judgement. When one
    is there, it is used and the model's own idea of the period is ignored.
    """
    text = fold(question)
    for pattern, kind in _PHRASES:
        if re.search(pattern, text):
            return Period(kind=kind)
    lowered = question.replace("İ", "i").replace("I", "ı").lower()
    for number, month in enumerate(MONTHS, 1):
        for match in re.finditer(rf"(?<![a-z]){month}", text):
            # "nişan" (an engagement party) folds to "nisan" (April); only the second is a month.
            if month == "nisan" and "ş" in lowered[match.start() : match.end()]:
                continue
            return Period(kind="ay", month=number)
    return None


def in_question(question: str, value: str) -> bool:
    """Whether a filter value could have come from the question, and was not made up."""
    text, wanted = fold(question), fold(value)
    first = wanted.split()[0] if wanted.split() else ""
    return bool(wanted) and (wanted in text or (len(first) >= 3 and first in text))


# The words people use for the things a ranking can be about, by word stem.
_NOUNS: tuple[tuple[str, str], ...] = (
    ("dugun", "etkinlik"),
    ("etkinlik", "etkinlik"),
    ("organizasyon", "etkinlik"),
    ("rezervasyon", "etkinlik"),
    ("musteri", "musteri"),
    ("urun", "urun"),
    ("tedarikci", "tedarikci"),
    ("kategori", "kategori"),
    ("magaza", "sube"),
    ("sube", "sube"),
    ("mekan", "sube"),
    ("sehir", "musteri_sehri"),
    ("segment", "segment"),
)


def named_dimensions(question: str) -> list[str]:
    """The dimensions whose everyday name appears in the question, in the order they appear."""
    text = fold(question)
    spots = []
    for stem, dimension in _NOUNS:
        match = re.search(rf"(?<![a-z]){stem}", text)
        if match:
            spots.append((match.start(), dimension))
    return list(dict.fromkeys(dimension for _, dimension in sorted(spots)))


# Things people will ask about that these records do not hold. Saying so beats the model finding
# the nearest measure and answering with that: revenue for profit, a customer for an employee.
_GAPS: tuple[tuple[str, str], ...] = (
    (
        r"(?<![a-z])kar(li|lilik|liligi|i|imiz|imizi)?(?![a-z])|(?<![a-z])marj|maliyet",
        "Kâr ve maliyet bilgisi bu kayıtlarda yok. Ciroyu ya da satılan miktarı sorabilirsin.",
    ),
    (
        r"(?<![a-z])(calisan|personel|maas)",
        "Çalışan ve maaş bilgisi bu kayıtlarda yok.",
    ),
)


def not_recorded(question: str) -> str | None:
    """Why this cannot be answered, if it asks about something the records do not hold."""
    text = fold(question)
    for pattern, reason in _GAPS:
        if re.search(pattern, text):
            return reason
    return None


_THINGS = "siparis|musteri|urun|fatura|etkinlik|dugun|rezervasyon|sonuc|rakam|tutar|sube|magaza"
_BACK = (
    rf"(?<![a-z])(bu|su|o) ({_THINGS})(ler|lar)"
    r"|(?<![a-z])(bunlar|sunlar|onlar)(in|i|a|dan|la)?(?![a-z])"
    r"|(?<![a-z])(yukaridaki|az onceki|onceki cevap|demin)"
)


def refers_back(question: str) -> bool:
    """'Bu siparişlerin hepsi...', 'bunların toplamı': a question about the previous answer.

    Each question is read on its own, there is no memory of the last one. Without this the model
    answers about all orders, which looks like an answer about "these" ones.
    """
    return re.search(_BACK, fold(question)) is not None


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
