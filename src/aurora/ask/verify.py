"""Before an answer is shown, ask once more: does this calculation answer that question?

The planner always finds some measure. Asked whether any revenue is inconsistent, it returns total
revenue. This second look gets the question and a plain description of what was calculated, and
says yes or no.

The first version gave this job to the model that plans, `gemma3:4b`. It said no to half of the
right answers and was removed. A model three times the size refuses those questions on its own, so
the check is back as something a second, larger model does, and only when one is given.
"""

import json
from datetime import date
from typing import Any

from aurora.ask.catalog import DIMENSIONS
from aurora.ask.describe import describe
from aurora.ask.query import Answer
from aurora.llm import TextModel

VERDICT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"verdict": {"type": "string", "enum": ["evet", "hayir"]}},
    "required": ["verdict"],
}

# None of these appear in the evaluation sets. Four yes against three no: the first version had
# more no than yes and leaned that way.
EXAMPLES = (
    ("kasımda kaç sipariş aldık", "Sipariş sayısı. Dönem: Kasım 2026. Tek bir toplam.", "evet"),
    (
        "anormal görünen sipariş var mı",
        "Sipariş sayısı. Dönem: Tüm zamanlar. Tek bir toplam.",
        "hayir",
    ),
    (
        "en çok ciro yapan 3 mağaza",
        "Satış cirosu. Dönem: Tüm zamanlar. Şube başına bir satır, büyükten küçüğe, ilk 3.",
        "evet",
    ),
    (
        "hangi müşteri en çok ürün iade etti",
        "Satılan miktar. Dönem: Tüm zamanlar. Müşteri başına bir satır, büyükten küçüğe, ilk 1.",
        "hayir",
    ),
    (
        "toptancılar bize ne kadar borçlu",
        "Açık alacak. Dönem: Tüm zamanlar. Müşteri segmenti: toptan. Tek bir toplam.",
        "evet",
    ),
    (
        "teslimatı geciken siparişler hangileri",
        "Sipariş sayısı. Dönem: Tüm zamanlar. Tek bir toplam.",
        "hayir",
    ),
    (
        "bu yıl mağazalar ne kadar sattı",
        "Satış cirosu. Dönem: 1 Ocak 2026 - 13 Aralık 2026. Şube başına bir satır.",
        "evet",
    ),
)


def calculation_text(answer: Answer, today: date) -> str:
    """What was calculated, in a sentence a person could check against their question."""
    said = describe(answer, today)
    parts = [f"{said.measure} ({said.meaning})", f"Dönem: {said.period}."]
    parts += [f"{label}: {value}." for label, value in said.filters]
    plan = answer.plan
    if not plan.group_by:
        parts.append("Tek bir toplam.")
    else:
        shape = " ve ".join(DIMENSIONS[name].label for name in plan.group_by) + " başına bir satır"
        if plan.sort:
            shape += ", büyükten küçüğe" if plan.sort == "desc" else ", küçükten büyüğe"
        if plan.limit:
            shape += f", ilk {plan.limit}"
        parts.append(shape + ".")
    return " ".join(parts)


def prompt_for(question: str, calculation: str) -> str:
    examples = "\n\n".join(
        f"Soru: {asked}\nHesap: {done}\nCevap: {json.dumps({'verdict': verdict})}"
        for asked, done, verdict in EXAMPLES
    )
    return f"""Bir kullanıcı şirket verisi hakkında soru sordu. Sistem aşağıdaki hesabı yaptı.
Bu hesap, sorulan şeyi veriyor mu?

"evet": hesap sorulanı veriyor. Soru gündelik dille, eksik ya da kısa yazılmış olabilir; makul
bir okumayla hesap soruyu karşılıyorsa evet de. Kararsız kaldıysan evet de.
"hayir": soru açıkça başka bir şey istiyor. Bir tutarsızlık, hata ya da neden soruyor, hesabın
saymadığı bir şeyi saymak istiyor ya da bu hesapta hiç olmayan bir bilgiyi soruyor.

{examples}

Soru: {question}
Hesap: {calculation}
Cevap:"""


def answers_it(question: str, answer: Answer, model: TextModel, today: date) -> bool:
    raw = model.answer_json(prompt_for(question, calculation_text(answer, today)), VERDICT_SCHEMA)
    try:
        return bool(json.loads(raw)["verdict"] == "evet")
    except (ValueError, KeyError, TypeError):
        return False  # no clear yes is a no
