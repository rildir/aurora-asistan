"""One box for both kinds of question: is it asking for a number, or for a rule?

"Vadesi geçmiş alacağımız ne kadar?" wants a figure from the records. "Vadesi geçen faturaya ne
kadar faiz işler?" wants a sentence from the house rules. The words overlap, the answers live in
different places. The model is asked only this, with two answers to pick from, and everything
after that is the path the question was sent down.
"""

import json
from dataclasses import dataclass
from typing import Any, Literal

from aurora.llm import TextModel

Kind = Literal["data", "docs"]

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"kind": {"type": "string", "enum": ["kayit", "kural"]}},
    "required": ["kind"],
}

# None of these are in the evaluation sets. Pairs on the same subject, so the subject cannot
# decide it.
EXAMPLES = (
    ("geçen hafta kaç iade aldık", "kayit"),
    ("iade edilen ürünün parası kaç günde ödenir", "kural"),
    ("Kütahya şubesinin bu ayki satışı", "kayit"),
    ("Kütahya'ya teslimat kaç gün sürüyor", "kural"),
    ("en çok borcu olan müşteri kim", "kayit"),
    ("borcunu ödemeyen müşteriye ne yapıyoruz", "kural"),
    ("bu yıl kaç nişan yaptık", "kayit"),
    ("nişan iptal edilirse kapora ne olur", "kural"),
    ("hangi tedarikçiden en çok aldık", "kayit"),
    ("tedarikçi seçerken kaç teklif almalıyız", "kural"),
    ("depoda kaç palet var", "kayit"),
    ("depo girişinde mal nasıl kontrol edilir", "kural"),
    ("bugün kaç misafir geldi", "kayit"),
    ("misafir sayısı kapasiteyi aşarsa ne olur", "kural"),
    ("tarihi geçen ürün kaç adet", "kayit"),
    ("tarihi geçen ürün nasıl imha edilir", "kural"),
)


@dataclass(frozen=True)
class Routed:
    kind: Kind
    sure: bool  # False: the model did not give a usable answer and the default was taken


def prompt_for(question: str) -> str:
    examples = "\n".join(f"Soru: {q}\nCevap: {kind}" for q, kind in EXAMPLES)
    return f"""Bir şirketin asistanına soru soruluyor. Asistanın iki kaynağı var.

kayit: satış, sipariş, alım, stok, fatura, alacak ve mekan rezervasyonu kayıtları. Soru bir
sayı, tutar, liste ya da sıralama istiyorsa: ne kadar, kaç tane, en çok hangisi, aylara göre.

kural: şirketin yazılı kuralları. İade, vade, gecikme faizi, iskonto, kapora ve iptal, teslimat,
stok ve satın alma prosedürü. Soru bir şeyin nasıl yapıldığını, izinli olup olmadığını, kaç gün
ya da yüzde kaç olduğunun kuralını soruyorsa. Soruda stok, depo, müşteri ya da tedarikçi geçmesi
onu kayıt yapmaz: "nasıl", "ne sıklıkla", "hangi gün", "ne yapıyoruz" diye soruyorsa kuraldır.

Sorunun hangi kaynağa gittiğini söyle. Emin değilsen kayit de.

{examples}

Soru: {question}
Cevap:"""


def route(question: str, model: TextModel) -> Routed:
    raw = model.answer_json(prompt_for(question), SCHEMA)
    try:
        picked = json.loads(raw)["kind"]
    except (ValueError, KeyError, TypeError):
        return Routed("data", sure=False)
    if picked == "kural":
        return Routed("docs", sure=True)
    return Routed("data", sure=picked == "kayit")
