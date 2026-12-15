"""Mend a plan with what is certain, before it runs.

The model's plan is a guess. Some of its usual slips can be fixed from facts: which stored values
the question names, and where those values actually live. Nothing here invents an answer. Where a
fix would itself be a guess, the plan is left alone and the query refuses it.
"""

import sqlite3

from aurora.ask.catalog import DIMENSIONS, METRICS, RANKS_CUSTOMERS_BY, SIBLINGS, Metric
from aurora.ask.linking import Mention, fold, in_question, named_dimensions, period_in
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


def _fits(db: sqlite3.Connection, metric: Metric, mention: Mention) -> bool:
    if mention.dimension not in metric.dimensions:
        return False
    try:
        resolve(db, metric, mention.dimension, mention.value)
    except PlanError:
        return False
    return True


def _right_side(db: sqlite3.Connection, plan: Plan, known: list[Mention]) -> Plan:
    """Switch to the sibling measure when a value the question names only exists over there."""
    sibling = METRICS.get(SIBLINGS.get(plan.metric, ""))
    if sibling is None:
        return plan
    metric = METRICS[plan.metric]
    # "kurumsal" is both a customer segment and a kind of event: one word, two readings. A word
    # is only out of place here if none of its readings fits this measure.
    words = {fold(mention.value) for mention in known}
    readings = {word: [m for m in known if fold(m.value) == word] for word in words}
    lost = [word for word in words if not any(_fits(db, metric, m) for m in readings[word])]
    if lost and all(any(_fits(db, sibling, m) for m in readings[word]) for word in lost):
        return plan.model_copy(update={"metric": sibling.name})
    return plan


def mend(db: sqlite3.Connection, plan: Plan, question: str, known: list[Mention]) -> Plan:
    if plan.metric not in METRICS:
        return plan
    plan = _right_side(db, plan, known)
    named = named_dimensions(question)
    picked = METRICS[plan.metric]
    ranks_customers = (
        plan.limit is not None
        and "musteri" in named
        and plan.group_by in ((), ("musteri",))
        and not any(dimension in picked.dimensions for dimension in named)
    )
    if ranks_customers and plan.metric in RANKS_CUSTOMERS_BY:
        plan = plan.model_copy(update={"metric": RANKS_CUSTOMERS_BY[plan.metric]})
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

    # "The 5 lowest" with nothing to rank is not a question about a total. Rank what the question
    # names, and if it names nothing, say so instead of answering with the total.
    sort = plan.sort
    if plan.limit is not None and not group_by:
        rankable = [d for d in named if d in metric.dimensions and d not in pinned]
        if not rankable:
            raise PlanError("Neyi sıralamam gerektiğini anlayamadım. Ürün mü, müşteri mi, şube mi?")
        group_by = (rankable[0],)
    elif not group_by:
        sort = None  # one number has no order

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
        update={"filters": tuple(filters), "group_by": group_by, "period": period, "sort": sort}
    )
