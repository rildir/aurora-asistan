"""aurora read <image>: read one invoice and say what needs a second look."""

import argparse
import sys
import time
from pathlib import Path

from aurora.invoice.reader import UnreadableInvoice, read_invoice
from aurora.llm import ModelError, OllamaModel


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aurora")
    commands = parser.add_subparsers(dest="command", required=True)
    read = commands.add_parser("read", help="read an invoice image")
    read.add_argument("image", type=Path)
    read.add_argument("--model", help="Ollama model name (default: gemma3:4b)")
    args = parser.parse_args(argv)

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


if __name__ == "__main__":
    raise SystemExit(main())
