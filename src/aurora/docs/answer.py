"""Answer from the passages that were found, or say the documents do not cover it.

The model gets the passages and must return the sentence it relied on, word for word. Code then
looks for that sentence in the passage. If it is not there, the answer is not shown: a model that
has to quote cannot answer from what it merely believes.

A real quote is not enough. In the first run the model quoted one passage and took "%10" from
another. So every figure in the answer must also stand in the passage it cites.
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


def _plain(text: str) -> str:
    return " ".join(fold(text).split()).strip(" .\"'")


def figures(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:[.,]\d+)*", text))


def answer(question: str, found: Sequence[Chunk], model: TextModel) -> DocAnswer | NotCovered:
    if not found:
        return NotCovered()
    raw = model.answer_json(prompt_for(question, found), schema(len(found)))
    try:
        data = json.loads(raw)
        if data["found"] is not True:
            return NotCovered()
        source = found[int(data["source"]) - 1] if int(data["source"]) >= 1 else None
        quote, text = str(data["quote"]).strip(), str(data["answer"]).strip()
    except (ValueError, KeyError, TypeError, IndexError):
        return NotCovered()
    if source is None or not text or len(_plain(quote)) < MIN_QUOTE:
        return NotCovered()
    said = f"{source.doc} / {source.section}: {text} «{quote}»"
    if _plain(quote) not in _plain(source.text):
        return NotCovered(NOT_PROVEN, said)
    if not figures(text) <= figures(source.text):
        return NotCovered(FIGURE_ELSEWHERE, said)
    return DocAnswer(text, quote, source)
