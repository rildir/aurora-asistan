"""Mend a plan with what is certain, before it runs.

The model's plan is a guess. Some of its usual slips can be fixed from facts: which stored values
the question names, and where those values actually live. Nothing here invents an answer. Where a
fix would itself be a guess, the plan is left alone and the query refuses it.
"""

import sqlite3

from aurora.ask.catalog import DIMENSIONS, METRICS, Metric
from aurora.ask.linking import Mention, in_question, period_in
from aurora.ask.plan import Filter, Period, Plan, PlanError
from aurora.ask.query import resolve


def _home(db: sqlite3.Connection, metric: Metric, chosen: Filter) -> Filter:
    """The filter as the model wrote it if that works, else under the one dimension that fits."""
    fits: list[Filter] = []
    for dimension in metric.dimensions:
        if DIMENSIONS[dimension].values is None:
            continue
        try:
            found = Filter(dimension=dimension, value=resolve(db, metric, dimension, chosen.value))
        except PlanError:
            continue
        if dimension == chosen.dimension:
            return found
        fits.append(found)
    return fits[0] if len(fits) == 1 else chosen


def mend(db: sqlite3.Connection, plan: Plan, question: str, known: list[Mention]) -> Plan:
    metric = METRICS.get(plan.metric)
    if metric is None:
        return plan

    # A value that is nowhere in the question is the model's invention, not something to look up.
    asked = [chosen for chosen in plan.filters if in_question(question, chosen.value)]
    filters = [_home(db, metric, chosen) for chosen in asked]
    # A value the question names, under a dimension this measure has, that the plan left out.
    for mention in known:
        alone = sum(m.dimension == mention.dimension for m in known) == 1
        used = any(f.dimension == mention.dimension for f in filters)
        if alone and not used and mention.dimension in metric.dimensions:
            filters.append(Filter(dimension=mention.dimension, value=mention.value))

    # Grouping by something that is pinned to one value only repeats that value on every row.
    pinned = {f.dimension for f in filters}
    group_by = tuple(name for name in plan.group_by if name not in pinned)

    stated = period_in(question)
    if metric.date is None:
        period = Period()  # a snapshot of now has no period
    elif stated is not None:
        period = stated
    elif plan.period.kind == "ay":
        period = Period()  # the question names no month; the model made one up
    else:
        period = plan.period

    return plan.model_copy(
        update={"filters": tuple(filters), "group_by": group_by, "period": period}
    )
