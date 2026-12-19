"""Where the seconds of one question went.

A question passes through a handful of steps: the router, the lookup, the plan, the query, or the
search and the quoted answer. `step` marks one of them, `recording` collects the marks. Outside a
recording a step costs nothing and writes nothing, so the code that answers questions does not
have to know whether anyone is watching the clock.
"""

import math
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from statistics import median

# The steps that wait for a model. Everything else is this program's own code.
MODEL_STEPS = frozenset({"route", "split", "plan", "check", "answer", "search"})

LABELS = {
    "route": "yönlendirme (model)",
    "split": "soruyu ikiye bölme (model)",
    "lookup": "dönem ve değerleri bulma",
    "plan": "plan seçimi (model)",
    "query": "sorguyu kurup çalıştırma",
    "check": "ikinci modelin kontrolü",
    "search": "kurallarda arama (embedding)",
    "answer": "alıntıyla cevap (model)",
}


@dataclass(frozen=True)
class Step:
    name: str
    seconds: float


_steps: ContextVar[list[Step] | None] = ContextVar("aurora_steps", default=None)


@contextmanager
def recording() -> Iterator[list[Step]]:
    """Collect the steps taken inside the block. The list fills as they finish."""
    steps: list[Step] = []
    token = _steps.set(steps)
    try:
        yield steps
    finally:
        _steps.reset(token)


@contextmanager
def step(name: str) -> Iterator[None]:
    steps = _steps.get()
    if steps is None:
        yield
        return
    started = time.perf_counter()
    try:
        yield
    finally:
        # Also when the step raised: a model that timed out is exactly the time worth seeing.
        steps.append(Step(name, time.perf_counter() - started))


def totals(steps: Sequence[Step]) -> dict[str, float]:
    """Seconds per step name, in the order the steps first ran. Twice the same step is added up."""
    summed: dict[str, float] = {}
    for one in steps:
        summed[one.name] = summed.get(one.name, 0.0) + one.seconds
    return {name: round(seconds, 4) for name, seconds in summed.items()}


def percentile(values: Sequence[float], share: float) -> float:
    """The value that `share` of the others are at or below. Nearest rank, no interpolation."""
    ordered = sorted(values)
    return ordered[max(math.ceil(share * len(ordered)), 1) - 1]


def report(per_question: Sequence[dict[str, float]]) -> str:
    """A table over many questions: how often each step ran, its median, its slow end, its share."""
    names: list[str] = []
    for steps in per_question:
        names.extend(name for name in steps if name not in names)
    everything = sum(sum(steps.values()) for steps in per_question)
    if not names or everything <= 0:
        return ""
    width = max(len(LABELS.get(name, name)) for name in names)
    lines = [f"  {'adım'.ljust(width)}  {'kaç kez':>7}  {'ortanca':>8}  {'%95':>8}  {'pay':>4}"]
    for name in names:
        took = [steps[name] for steps in per_question if name in steps]
        lines.append(
            f"  {LABELS.get(name, name).ljust(width)}  {len(took):>7}"
            f"  {median(took):>6.2f} s  {percentile(took, 0.95):>6.2f} s"
            f"  {sum(took) / everything:>4.0%}"
        )
    waiting = sum(
        seconds for steps in per_question for name, seconds in steps.items() if name in MODEL_STEPS
    )
    lines.append(f"Ölçülen sürenin {waiting / everything:.0%} kadarı model beklenerek geçti.")
    return "\n".join(lines)
