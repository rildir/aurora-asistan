"""aurora read <image> reads one invoice; aurora eval <folder> measures the reader."""

import argparse
import json
import sys
import time
from pathlib import Path

from aurora import eval as evaluation
from aurora.invoice.reader import UnreadableInvoice, read_invoice
from aurora.llm import ModelError, OllamaModel


def _read(args: argparse.Namespace) -> int:
    if not args.image.is_file():
        print(f"No such file: {args.image}", file=sys.stderr)
        return 2
    model = OllamaModel(model=args.model)
    started = time.perf_counter()
    try:
        reading = read_invoice(args.image.read_bytes(), model)
    except ModelError as error:
        print(error, file=sys.stderr)
        return 2
    except UnreadableInvoice as error:
        print(f"{error}\n--- the model said ---\n{error.raw}", file=sys.stderr)
        return 2
    seconds = time.perf_counter() - started

    print(reading.invoice.model_dump_json(indent=2))
    print(f"\n{model.model}, {seconds:.1f} s", file=sys.stderr)
    if not reading.findings:
        print("All checks passed.", file=sys.stderr)
        return 0
    print(f"{len(reading.findings)} field(s) need a second look:", file=sys.stderr)
    for finding in reading.findings:
        print(f"  [{finding.severity}] {finding.field}: {finding.message}", file=sys.stderr)
    return 1


def _eval(args: argparse.Namespace) -> int:
    if not args.folder.is_dir():
        print(f"No such folder: {args.folder}", file=sys.stderr)
        return 2
    cases = evaluation.load_cases(args.folder)[: args.limit]
    if not cases:
        print(f"No invoices with answers in {args.folder}", file=sys.stderr)
        return 2
    model = OllamaModel(model=args.model)
    results = []
    try:
        for result in evaluation.run(cases, model, pause=args.pause):
            results.append(result)
            state = "ok" if result.correct else "unreadable" if result.unreadable else "wrong"
            print(
                f"[{len(results)}/{len(cases)}] {result.name}: {state}, {result.seconds:.1f} s",
                file=sys.stderr,
            )
    except ModelError as error:
        print(error, file=sys.stderr)
        return 2
    text = evaluation.report(results, model.model)
    if args.details:
        args.details.parent.mkdir(parents=True, exist_ok=True)
        args.details.write_text(
            json.dumps(evaluation.details(results), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(f"Written to {args.out}", file=sys.stderr)
    else:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
        print(text)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aurora")
    commands = parser.add_subparsers(dest="command", required=True)

    read = commands.add_parser("read", help="read an invoice image")
    read.add_argument("image", type=Path)
    read.add_argument("--model", help="Ollama model name (default: gemma3:4b)")
    read.set_defaults(run=_read)

    measure = commands.add_parser("eval", help="measure the reader on invoices with known answers")
    measure.add_argument("folder", type=Path)
    measure.add_argument("--model", help="Ollama model name (default: gemma3:4b)")
    measure.add_argument("--limit", type=int, help="only the first N invoices")
    measure.add_argument(
        "--pause", type=float, default=1.0, help="seconds to rest between invoices"
    )
    measure.add_argument("--out", type=Path, help="write the report to this file")
    measure.add_argument("--details", type=Path, help="write expected and read values here")
    measure.set_defaults(run=_eval)

    args = parser.parse_args(argv)
    return int(args.run(args))


if __name__ == "__main__":
    raise SystemExit(main())
