"""Answer from the passages that were found, or say the documents do not cover it.

The model gets the passages and must return the sentence it relied on, word for word. Code then
looks for that sentence in the passage. If it is not there, the answer is not shown: a model that
has to quote cannot answer from what it merely believes.

A real quote is not enough. In the first run the model quoted one passage and took "%10" from
another. So every figure in the answer must also stand in the passage it cites.

Word for word does not mean character for character. The second run threw out right answers for
a heading copied in front of the quote, a quote filed under the wrong passage number, one wrong
letter ("tarihiye"), and "09:00" written for "09.00". So the match ignores punctuation and
headings, looks through every passage shown, and lets a word be off by one letter, at most two
such words. A changed word is still a different quote: making a Turkish verb negative changes at
least two letters ("verilir", "verilmez"), and numbers must match exactly.
"""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from aurora.ask.linking import fold
from aurora.docs.chunks import Chunk
from aurora.llm import TextModel

NOT_COVERED = "Belgelerde bununla ilgili bir kural bulamadım."
NOT_PROVEN = "Cevabı belgelerdeki bir cümleyle doğrulayamadım, o yüzden göstermiyorum."
FIGURE_ELSEWHERE = "Cevaptaki bir rakam gösterilen bölümde geçmiyor, o yüzden göstermiyorum."
MIN_QUOTE = 12  # shorter than this, a "quote" could be found in any passage


@dataclass(frozen=True)
class DocAnswer:
    text: str
    quote: str
    source: Chunk


@dataclass(frozen=True)
class NotCovered:
    reason: str = NOT_COVERED
    said: str = ""  # what the model wanted to answer, kept for the evaluation report


def schema(passages: int) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "found": {"type": "boolean"},
            "source": {"type": "integer", "minimum": 0, "maximum": passages},
            "quote": {"type": "string"},
            "answer": {"type": "string"},
        },
        "required": ["found", "source", "quote", "answer"],
    }


def prompt_for(question: str, found: Sequence[Chunk]) -> str:
    passages = "\n\n".join(
        f"[{number}] {chunk.title} / {chunk.section}\n{chunk.text}"
        for number, chunk in enumerate(found, 1)
    )
    return f"""Bir şirketin iç kurallarından alınmış bölümler aşağıda. Soruyu yalnızca bu
bölümlere dayanarak cevapla. Kendi bilgini kullanma.

{passages}

Kurallar:
- Cevap bölümlerden birinde açıkça yazıyorsa found true olsun.
- source: cevabı bulduğun bölümün numarası.
- quote: o bölümden, cevabı içeren cümle. Harfi harfine kopyala, değiştirme, kısaltma.
- answer: soruya bir iki cümlelik kısa Türkçe cevap.
- Bölümlerin hiçbiri soruyu cevaplamıyorsa found false, source 0, quote ve answer boş olsun.
  Yakın bir konudan tahmin yürütme.

Soru: {question}
JSON:"""


TYPOS = 2  # words in a quote that may be off by one letter


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9%]+", fold(text))


def figures(text: str) -> set[str]:
    """The runs of digits: "09:00" and "09.00" both give 09 and 00, "%2,5" gives 2 and 5."""
    return set(re.findall(r"\d+", text))


def _one_letter_apart(a: str, b: str) -> bool:
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b, strict=True)) == 1
    short, long = sorted((a, b), key=len)
    return any(long[:i] + long[i + 1 :] == short for i in range(len(long)))


def _typo(a: str, b: str) -> bool:
    plain = not any(c.isdigit() for c in a + b)
    return plain and min(len(a), len(b)) > 4 and _one_letter_apart(a, b)


def quoted_in(quote: str, chunk: Chunk) -> bool:
    """Is the quote in the passage, give or take punctuation, the heading and a typo or two."""
    asked = _words(quote)
    for heading in (_words(chunk.section), _words(chunk.title)):
        if heading and asked[: len(heading)] == heading:
            asked = asked[len(heading) :]
    held = _words(chunk.text)
    if not asked or len(asked) > len(held):
        return False
    for start in range(len(held) - len(asked) + 1):
        window = held[start : start + len(asked)]
        off = [(a, b) for a, b in zip(asked, window, strict=True) if a != b]
        if len(off) <= TYPOS and all(_typo(a, b) for a, b in off):
            return True
    return False


def answer(question: str, found: Sequence[Chunk], model: TextModel) -> DocAnswer | NotCovered:
    if not found:
        return NotCovered()
    raw = model.answer_json(prompt_for(question, found), schema(len(found)))
    try:
        data = json.loads(raw)
        if data["found"] is not True:
            return NotCovered()
        cited = int(data["source"])
        quote, text = str(data["quote"]).strip(), str(data["answer"]).strip()
    except (ValueError, KeyError, TypeError):
        return NotCovered()
    if not 1 <= cited <= len(found) or not text or len("".join(_words(quote))) < MIN_QUOTE:
        return NotCovered()
    named = found[cited - 1]
    said = f"{named.doc} / {named.section}: {text} «{quote}»"
    # The passage the quote is really in is the source, whatever number the model wrote.
    holding = [chunk for chunk in (named, *found) if quoted_in(quote, chunk)]
    if not holding:
        return NotCovered(NOT_PROVEN, said)
    source = holding[0]
    if not figures(text) | figures(quote) <= figures(source.text):
        return NotCovered(FIGURE_ELSEWHERE, said)
    return DocAnswer(text, quote, source)
