"""A plan: what to measure, sliced how, over which period. The model fills this in."""

from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from aurora.ask.catalog import DIMENSIONS, METRICS

PeriodKind = Literal["tum_zamanlar", "bu_ay", "gecen_ay", "bu_yil", "son_7_gun", "son_30_gun", "ay"]


class PlanError(ValueError):
    """The plan asks for something that is not in the catalog. The message is safe to show."""


class Filter(BaseModel):
    model_config = ConfigDict(frozen=True)

    dimension: str
    value: str


class Period(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: PeriodKind = "tum_zamanlar"
    month: int | None = Field(default=None, ge=1, le=12)  # with kind "ay": a month of this year

    def dates(self, today: date) -> tuple[date, date] | None:
        """First and last day, both included; None for all time."""
        first_of_month = today.replace(day=1)
        match self.kind:
            case "tum_zamanlar":
                return None
            case "bu_ay":
                return first_of_month, today
            case "gecen_ay":
                last = first_of_month - timedelta(days=1)
                return last.replace(day=1), last
            case "bu_yil":
                return today.replace(month=1, day=1), today
            case "son_7_gun":
                return today - timedelta(days=6), today
            case "son_30_gun":
                return today - timedelta(days=29), today
            case "ay":
                if self.month is None:
                    raise PlanError("Hangi ay olduğu belirtilmemiş.")
                first = date(today.year, self.month, 1)
                following = date(today.year + self.month // 12, self.month % 12 + 1, 1)
                return first, following - timedelta(days=1)


class Plan(BaseModel):
    model_config = ConfigDict(frozen=True)

    metric: str
    group_by: tuple[str, ...] = ()
    filters: tuple[Filter, ...] = ()
    period: Period = Period()
    sort: Literal["desc", "asc"] | None = None
    limit: int | None = Field(default=None, ge=1, le=200)

    def check(self) -> None:
        """Raise PlanError unless every name in the plan is in the catalog and fits together."""
        metric = METRICS.get(self.metric)
        if metric is None:
            raise PlanError(f"'{self.metric}' diye bir ölçü yok.")
        if len(self.group_by) > 2:
            raise PlanError("En fazla iki kırılım seçilebilir.")
        if len(set(self.group_by)) != len(self.group_by):
            raise PlanError("Aynı kırılım iki kez seçilmiş.")
        for name in (*self.group_by, *(f.dimension for f in self.filters)):
            if name not in metric.dimensions:
                label = DIMENSIONS[name].label if name in DIMENSIONS else name
                raise PlanError(f"'{metric.label}' için '{label}' kırılımı yok.")
        if metric.date is None and self.period.kind != "tum_zamanlar":
            raise PlanError(f"'{metric.label}' şu anki durumu gösterir, dönem verilemez.")
        if any(f.dimension == "ay" for f in self.filters):
            raise PlanError("Ay, filtre olarak değil dönem olarak verilir.")
