"""Say in words what an answer measured, so a wrong reading of the question can be seen."""

from dataclasses import dataclass
from datetime import date

from aurora.ask.catalog import DIMENSIONS, METRICS
from aurora.ask.query import Answer

MONTHS = (
    "Ocak",
    "Şubat",
    "Mart",
    "Nisan",
    "Mayıs",
    "Haziran",
    "Temmuz",
    "Ağustos",
    "Eylül",
    "Ekim",
    "Kasım",
    "Aralık",
)


@dataclass(frozen=True)
class Description:
    measure: str
    meaning: str
    period: str
    filters: tuple[tuple[str, str], ...]


def day_text(day: date) -> str:
    return f"{day.day} {MONTHS[day.month - 1]} {day.year}"


def period_text(answer: Answer, today: date) -> str:
    metric = METRICS[answer.plan.metric]
    if metric.date is None:
        return f"Şu anki durum ({day_text(today)})"
    dates = answer.plan.period.dates(today)
    if dates is None:
        return "Tüm zamanlar"
    first, last = dates
    if first.day == 1 and (first.year, first.month) == (last.year, last.month):
        whole = f"{MONTHS[first.month - 1]} {first.year}"
        return whole if last != today else f"{whole} ({first.day}-{last.day})"
    return f"{day_text(first)} - {day_text(last)}"


def describe(answer: Answer, today: date) -> Description:
    metric = METRICS[answer.plan.metric]
    filters = tuple(
        (DIMENSIONS[chosen.dimension].label, str(answer.params[f"f{index}"]))
        for index, chosen in enumerate(answer.plan.filters)
    )
    # The first sentence says what is counted; the rest is help for the model, not the reader.
    meaning = metric.description.split(" Şöyle de sorulur")[0]
    return Description(metric.label, meaning, period_text(answer, today), filters)
