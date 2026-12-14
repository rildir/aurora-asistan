"""From a question in Turkish to a plan. The only place a model is involved."""

import json
from dataclasses import dataclass
from datetime import date
from typing import Any, get_args

from pydantic import ValidationError

from aurora.ask.catalog import DIMENSIONS, METRICS
from aurora.ask.linking import Mention
from aurora.ask.plan import Filter, Period, PeriodKind, Plan
from aurora.llm import TextModel

NONE = "yok"
# Only dimensions with a list of stored values can be filtered on: not a month, not one booking.
FILTERABLE = [d.name for d in DIMENSIONS.values() if d.values is not None]

PLAN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "metric": {"type": "string", "enum": [*METRICS, NONE]},
        "group_by": {"type": "array", "items": {"type": "string", "enum": list(DIMENSIONS)}},
        "filters": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "dimension": {"type": "string", "enum": FILTERABLE},
                    "value": {"type": "string"},
                },
                "required": ["dimension", "value"],
            },
        },
        "period": {"type": "string", "enum": list(get_args(PeriodKind))},
        "month": {"type": "integer", "minimum": 0, "maximum": 12},
        "sort": {"type": "string", "enum": ["desc", "asc", NONE]},
        "limit": {"type": "integer", "minimum": 0, "maximum": 200},
    },
    "required": ["metric", "group_by", "filters", "period", "month", "sort", "limit"],
}

# None of these appear in the evaluation set.
EXAMPLES = [
    (
        "Ekim ayında Bandırma mağazası kaç sipariş aldı?",
        {
            "metric": "siparis_sayisi",
            "group_by": [],
            "filters": [{"dimension": "sube", "value": "Bandırma"}],
            "period": "ay",
            "month": 10,
            "sort": NONE,
            "limit": 0,
        },
    ),
    (
        "Bu yıl en çok misafir ağırlayan mekan hangisi?",
        {
            "metric": "misafir_sayisi",
            "group_by": ["sube"],
            "filters": [],
            "period": "bu_yil",
            "month": 0,
            "sort": "desc",
            "limit": 1,
        },
    ),
    (
        "Kırtasiye ürünlerinin stok durumu nedir?",
        {
            "metric": "stok",
            "group_by": ["urun"],
            "filters": [{"dimension": "kategori", "value": "Kırtasiye"}],
            "period": "tum_zamanlar",
            "month": 0,
            "sort": NONE,
            "limit": 0,
        },
    ),
    (
        "en çok satan 3 kategori hangisi",
        {
            "metric": "satis_adedi",
            "group_by": ["kategori"],
            "filters": [],
            "period": "tum_zamanlar",
            "month": 0,
            "sort": "desc",
            "limit": 3,
        },
    ),
    (
        "geçen hafta en az satış yapan mağazalar",
        {
            "metric": "ciro",
            "group_by": ["sube"],
            "filters": [],
            "period": "son_7_gun",
            "month": 0,
            "sort": "asc",
            "limit": 0,
        },
    ),
    (
        "en kalabalık 3 nişanı sırala",
        {
            "metric": "misafir_sayisi",
            "group_by": ["etkinlik"],
            "filters": [{"dimension": "etkinlik_turu", "value": "nişan"}],
            "period": "tum_zamanlar",
            "month": 0,
            "sort": "desc",
            "limit": 3,
        },
    ),
    (
        "Personel devir oranımız nedir?",
        {
            "metric": NONE,
            "group_by": [],
            "filters": [],
            "period": "tum_zamanlar",
            "month": 0,
            "sort": NONE,
            "limit": 0,
        },
    ),
]


@dataclass(frozen=True)
class NoPlan:
    """The model could not, or should not, turn the question into a plan."""

    reason: str


def prompt_for(question: str, today: date, known: list[Mention] | None = None) -> str:
    metrics = "\n".join(
        f"- {m.name}: {m.label}. {m.description} Kırılımlar: {', '.join(m.dimensions)}"
        for m in METRICS.values()
    )
    dimensions = "\n".join(f"- {d.name}: {d.label}" for d in DIMENSIONS.values())
    found = "".join(f"\n- {m.dimension}: {m.value}" for m in known or [])
    hints = (
        f"\nSoruda geçen kayıtlı değerler (bunları filtre olarak kullan):{found}\n" if found else ""
    )
    examples = "\n\n".join(
        f"Soru: {asked}\nPlan: {json.dumps(plan, ensure_ascii=False)}" for asked, plan in EXAMPLES
    )
    return f"""Bir şirketin verisi hakkında sorulan soruyu bir plana çeviriyorsun. Soruyu sen
cevaplamıyorsun, yalnızca planı JSON olarak yazıyorsun.

Bugün: {today.isoformat()}

Ölçüler:
{metrics}

Kırılımlar:
{dimensions}

Kurallar:
- Mekan, düğün, nişan, etkinlik, rezervasyon ya da misafir soruluyorsa mekan_cirosu,
  rezervasyon_sayisi ya da misafir_sayisi kullan. ciro yalnızca mağaza satışlarıdır.
- "Vadesi geçmiş" deniyorsa vadesi_gecmis_alacak, denmiyorsa acik_alacak.
- Sorular gündelik dille, küçük harfle ve soru işareti olmadan da yazılabilir. "Para kazandıran",
  "gelir getiren", "satış yapan" ciro demektir; "en çok satan" satılan miktardır.
- Tek tek düğün, nişan ya da etkinlik sıralanacaksa group_by "etkinlik" olur.
- metric: sorunun istediği ölçü. Listede karşılığı yoksa ya da soru veriyi değiştirmek istiyorsa
  "{NONE}" yaz. Yakın bir ölçüyle idare etme.
- group_by: "şubelere göre", "hangi ürün", "aylara göre" gibi ifadelerde ilgili kırılım. Tek bir
  toplam isteniyorsa boş liste.
- filters: soruda adı geçen belirli şube, ürün, kategori, müşteri, segment, şehir, tedarikçi ya da
  etkinlik türü. Değeri soruda geçtiği gibi yaz.
- period: bu_ay, gecen_ay, bu_yil, son_7_gun, son_30_gun. Soruda bir ay adı (ocak, şubat, ...)
  geçiyorsa "ay" ve month alanına ayın numarası. Ay adı geçmiyorsa period "ay" olamaz. Dönem
  belirtilmemişse tum_zamanlar. "Aylara göre" bir dönem değil, kırılımdır. period "ay" değilse
  month 0.
- sort ve limit: "en çok", "en yüksek" için desc; "en az", "en düşük" için asc. "Hangisi" tek
  sonuç ister, limit 1. "İlk 5", "en çok satan 3" gibi ifadelerde o sayı. Sıralama istenmiyorsa
  sort "{NONE}", limit 0.

Örnekler:

{examples}

Soru: {question}
{hints}Plan:"""


def make_plan(
    question: str, model: TextModel, today: date, known: list[Mention] | None = None
) -> Plan | NoPlan:
    raw = model.answer_json(prompt_for(question, today, known), PLAN_SCHEMA)
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("not an object")
        if data.get("metric") == NONE:
            return NoPlan("Bu soruyu eldeki ölçülerle cevaplayamıyorum.")
        sort = data.get("sort")
        return Plan(
            metric=data["metric"],
            group_by=tuple(data.get("group_by") or ()),
            filters=tuple(Filter(**item) for item in data.get("filters") or ()),
            period=Period(
                kind=data.get("period") or "tum_zamanlar", month=data.get("month") or None
            ),
            sort=sort if sort in ("desc", "asc") else None,
            limit=data.get("limit") or None,
        )
    except (ValueError, KeyError, TypeError, ValidationError):
        return NoPlan("Soruyu anlayamadım.")
