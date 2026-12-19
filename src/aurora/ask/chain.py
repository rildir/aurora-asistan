"""Questions that need two queries: "the store that sold the most last month, what is it owed?"

One model call splits the question, or says it is a single question. Each half then goes down
the usual path, with all of its checks. The model never sees a result: code takes the one row the
first half found, writes its name into the second half, and checks afterwards that the second
query really filtered on that name. If that link is missing, it refuses. If the split does not
look like two real steps, the question is answered as the single question it probably is.
"""

import json
import sqlite3
from dataclasses import dataclass
from datetime import date
from typing import Any

from aurora.ask.assistant import Refusal, Trace, ask_traced
from aurora.ask.linking import asks_to_change, refers_back
from aurora.ask.planner import FILTERABLE
from aurora.ask.query import Answer
from aurora.llm import TextModel
from aurora.timing import step

HOLE = "BULUNAN"

SPLIT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "adim": {"type": "integer", "enum": [1, 2]},
        "ilk": {"type": "string"},
        "sonra": {"type": "string"},
    },
    "required": ["adim", "ilk", "sonra"],
}

# None of these appear in the evaluation sets.
EXAMPLES = [
    ("Ekim ayında Bandırma mağazası kaç sipariş aldı?", {"adim": 1, "ilk": "", "sonra": ""}),
    ("Bu yıl en çok misafir ağırlayan mekan hangisi?", {"adim": 1, "ilk": "", "sonra": ""}),
    (
        "Bu yıl en çok misafir ağırlayan mekanın kasım cirosu ne kadar?",
        {
            "adim": 2,
            "ilk": "Bu yıl en çok misafir ağırlayan mekan hangisi?",
            "sonra": f"{HOLE} mekanının kasım cirosu ne kadar?",
        },
    ),
    (
        "En çok satan kategorinin stok durumu nedir?",
        {
            "adim": 2,
            "ilk": "En çok satan kategori hangisi?",
            "sonra": f"{HOLE} kategorisinin stok durumu nedir?",
        },
    ),
    ("Vadesi geçmiş alacağı en yüksek 5 müşteri?", {"adim": 1, "ilk": "", "sonra": ""}),
    (
        "Geçen ay en az sipariş alan şubenin açık alacağı ne kadar?",
        {
            "adim": 2,
            "ilk": "Geçen ay en az sipariş alan şube hangisi?",
            "sonra": f"{HOLE} şubesinin açık alacağı ne kadar?",
        },
    ),
]


@dataclass(frozen=True)
class Chain:
    """Two answers, the second one asked about what the first one found."""

    first: Answer
    found: str
    second: Answer


def prompt_for(question: str) -> str:
    examples = "\n\n".join(
        f"Soru: {asked}\nCevap: {json.dumps(split, ensure_ascii=False)}"
        for asked, split in EXAMPLES
    )
    return f"""Bir şirketin verisi hakkında sorulan soruya bakıyorsun. Soruyu cevaplamıyorsun,
yalnızca tek sorguyla mı iki sorguyla mı cevaplanacağını söylüyorsun.

- Çoğu soru tek sorgudur: adim 1, ilk ve sonra boş.
- Soru önce bir şeyi buldurup ("en çok ciro yapan mağaza") sonra o bulunan şey hakkında başka
  bir şey soruyorsa ("... alacağı ne kadar") iki sorgudur: adim 2. "ilk" bulunacak şeyi soran
  tam bir soru olur ve tek bir sonuç ister. "sonra" ikinci sorudur, bulunacak şeyin adının
  geleceği yere {HOLE} yazılır.
- Sıralama ya da "en çok 5" gibi listeler tek sorgudur.
- Soruya yeni bilgi ekleme, sorudaki dönemleri olduğu gibi taşı.

Örnekler:

{examples}

Soru: {question}
Cevap:"""


def split(question: str, model: TextModel) -> tuple[str, str] | None:
    """The two halves, or None when it is one question or the split cannot be used."""
    try:
        data = json.loads(model.answer_json(prompt_for(question), SPLIT_SCHEMA))
        if data["adim"] != 2:
            return None
        first, then = str(data["ilk"]).strip(), str(data["sonra"]).strip()
    except (ValueError, KeyError, TypeError):
        return None
    if not first or then.count(HOLE) != 1:
        return None
    return first, then


def ask_chained(
    question: str, model: TextModel, db: sqlite3.Connection, today: date
) -> tuple[Answer | Chain | Refusal, Trace]:
    # These are refused before any model is asked, exactly as for a single question.
    if asks_to_change(question) or refers_back(question):
        return ask_traced(question, model, db, today)
    with step("split"):
        halves = split(question, model)
    if halves is None:
        return ask_traced(question, model, db, today)

    def refuse(reason: str, trace: Trace) -> tuple[Refusal, Trace]:
        return Refusal(reason), Trace(question, "plan_error", trace.picked, reason=reason)

    # A splitter that is too eager is the main risk: most questions are one question. So every
    # sign that this was not really two steps sends the question back down the single path.
    first, _ = ask_traced(halves[0], model, db, today)
    if (
        isinstance(first, Refusal)
        or len(first.rows) != 1
        or len(first.plan.group_by) != 1
        or first.plan.group_by[0] not in FILTERABLE
    ):
        return ask_traced(question, model, db, today)
    found = str(first.rows[0][0])
    second, second_trace = ask_traced(halves[1].replace(HOLE, found), model, db, today)
    if isinstance(second, Refusal):
        return refuse(
            f"'{found}' bulundu ama ikinci adımı cevaplayamadım. " + second.reason, second_trace
        )
    if found not in second.params.values():
        return refuse(f"İkinci sorgu '{found}' ile süzülmedi, sonucu göstermiyorum.", second_trace)
    if (second.plan.metric, second.plan.period) == (first.plan.metric, first.plan.period):
        # "Which store had the most cancellations?" split into "which store" and "how many
        # there": the second half asks nothing new, the question wanted the store.
        return ask_traced(question, model, db, today)
    trace = Trace(question, "answered", second_trace.picked, second.plan, len(second.rows))
    return Chain(first, found, second), trace
