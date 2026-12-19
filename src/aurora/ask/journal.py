"""A line for every question asked from the page: what was asked, where it ended, what ran.

The file stays on the machine. It is how real questions get collected, and the place to look
when an answer was wrong: did the model pick the wrong plan, or did the mending change it?
"""

import json
from collections import Counter
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from aurora import timing
from aurora.ask.assistant import Trace

SHOWN = 20
ENDINGS = {
    "answered": "cevaplandı",
    "no_plan": "model listede karşılığını bulamadı",
    "plan_error": "plan çalıştırılamadı",
    "not_what_was_asked": "ikinci model, hesabın soruyu karşılamadığını söyledi",
    "not_recorded": "kayıtlarda olmayan bir şey soruldu",
    "refers_back": "önceki cevaba gönderme yapıldı",
    "asks_to_change": "veriyi değiştirmek istedi",
    "rule_answered": "kurallardan cevaplandı",
    "rule_not_covered": "kurallarda karşılığı bulunamadı",
}


def write(
    path: Path,
    trace: Trace,
    seconds: float,
    model: str,
    now: datetime,
    steps: Sequence[timing.Step] = (),
) -> None:
    """`steps`: where the seconds went, if somebody was keeping time."""
    entry: dict[str, Any] = {
        "at": now.isoformat(timespec="seconds"),
        "question": trace.question,
        "ended": trace.ended,
        "picked": trace.picked.model_dump(mode="json") if trace.picked else None,
        "ran": trace.ran.model_dump(mode="json") if trace.ran else None,
        "rows": trace.rows,
        "reason": trace.reason,
        "seconds": round(seconds, 2),
        "model": model,
    }
    if steps:
        entry["steps"] = timing.totals(steps)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(entry, ensure_ascii=False) + "\n")


def read(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def mended(entry: dict[str, Any]) -> bool:
    return bool(entry["ended"] == "answered" and entry["picked"] != entry["ran"])


def _changes(entry: dict[str, Any]) -> str:
    picked, ran = entry["picked"], entry["ran"]
    return ", ".join(
        f"{key}: {json.dumps(picked[key], ensure_ascii=False)} → "
        f"{json.dumps(ran[key], ensure_ascii=False)}"
        for key in ran
        if picked[key] != ran[key]
    )


def summary(entries: list[dict[str, Any]]) -> str:
    if not entries:
        return "Henüz kayıtlı soru yok. Sorular, sayfadan sorulduğunda buraya yazılır."
    counts = Counter(entry["ended"] for entry in entries)
    answered = [entry for entry in entries if entry["ended"] == "answered"]
    fixed = [entry for entry in answered if mended(entry)]
    parts = [f"{len(entries)} soru, {entries[0]['at'][:10]} ile {entries[-1]['at'][:10]} arası"]
    parts.append(
        "\n".join(
            f"  {counts[ended]:>4}  {label}" for ended, label in ENDINGS.items() if counts[ended]
        )
    )
    if answered:
        slowest = max(entry["seconds"] for entry in answered)
        mean = sum(entry["seconds"] for entry in answered) / len(answered)
        parts.append(
            f"Cevaplananların {len(fixed)} tanesinde kod modelin planını düzeltti."
            f" Ortalama {mean:.1f} sn, en yavaşı {slowest:.1f} sn."
        )
    # Older lines have no steps: the journal was kept before the clock was.
    timed = [entry["steps"] for entry in entries if entry.get("steps")]
    table = timing.report(timed)
    if table:
        parts.append(f"Zaman nereye gitti ({len(timed)} soru)\n{table}")
    refused = [entry for entry in entries if entry["ended"] != "answered"][-SHOWN:]
    if refused:
        lines = [f"  - {entry['question']}\n      {entry['reason']}" for entry in refused]
        parts.append("\n".join(["Cevaplanmayanlar (son 20)", *lines]))
    if fixed:
        lines = [f"  - {entry['question']}\n      {_changes(entry)}" for entry in fixed[-SHOWN:]]
        parts.append("\n".join(["Kodun düzelttikleri (son 20)", *lines]))
    return "\n\n".join(parts)
