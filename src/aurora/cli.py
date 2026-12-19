"""aurora ask "soru" answers a question about the demo company; ask-eval measures it.

brief lists what needs attention today, without a model. log shows what was asked from the page.

docs-ask answers from the house rules; docs-eval measures the search and the answers.
serve sends each question to the records or the rules; route-eval measures that choice.

read and eval belong to the invoice reader.
"""

import argparse
import json
import sys
import time
from pathlib import Path

from aurora import brief as morning
from aurora import demo, route_eval, timing
from aurora import eval as evaluation
from aurora.ask import evaluate as ask_evaluation
from aurora.ask import journal
from aurora.ask.assistant import Refusal, as_text, ask
from aurora.ask.chain import Chain, ask_chained
from aurora.ask.query import Answer, open_read_only
from aurora.docs import evaluate as docs_evaluation
from aurora.docs import qdrant_store
from aurora.docs.answer import DocAnswer, answer
from aurora.docs.chunks import load as load_docs
from aurora.docs.library import Library
from aurora.docs.search import Vectors, search
from aurora.invoice.reader import UnreadableInvoice, read_invoice
from aurora.llm import ModelError, OllamaModel, OpenAIModel, chat_model, embedder


def _read(args: argparse.Namespace) -> int:
    if not args.image.is_file():
        print(f"No such file: {args.image}", file=sys.stderr)
        return 2
    model = chat_model(args.model)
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
    model = chat_model(args.model)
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


DEMO_DB = Path(".aurora/demo.sqlite3")
JOURNAL = Path(".aurora/questions.jsonl")


def _demo_db(path: Path) -> Path:
    if not path.is_file():
        print(f"Building the demo company in {path} ...", file=sys.stderr)
        demo.build(path)
    return path


def _checker(args: argparse.Namespace) -> OllamaModel | OpenAIModel | None:
    return chat_model(args.checker) if args.checker else None


def _ask(args: argparse.Namespace) -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    db = open_read_only(_demo_db(args.db))
    model = chat_model(args.model)
    started = time.perf_counter()
    try:
        got: Answer | Chain | Refusal
        with timing.recording() as steps:
            if args.two_step:
                got = ask_chained(args.question, model, db, demo.TODAY)[0]
            else:
                got = ask(args.question, model, db, demo.TODAY, _checker(args))
    except ModelError as error:
        print(error, file=sys.stderr)
        return 2
    if isinstance(got, Chain):
        print(f"1. adım\n{as_text(got.first)}\n\n2. adım ({got.found})\n{as_text(got.second)}")
    else:
        print(got.reason if isinstance(got, Refusal) else as_text(got))
    print(f"\n{model.model}, {time.perf_counter() - started:.1f} s", file=sys.stderr)
    if args.timing:
        for name, seconds in timing.totals(steps).items():
            print(f"  {timing.LABELS.get(name, name)}: {seconds:.2f} s", file=sys.stderr)
    return 1 if isinstance(got, Refusal) else 0


def _ask_eval(args: argparse.Namespace) -> int:
    if not args.questions.is_file():
        print(f"No such file: {args.questions}", file=sys.stderr)
        return 2
    questions = ask_evaluation.load_questions(args.questions)[: args.limit]
    db = open_read_only(_demo_db(args.db))
    model = chat_model(args.model)
    results = []
    try:
        if args.checker:
            print(f"Planning all {len(questions)} questions first ...", file=sys.stderr)
        for result in ask_evaluation.run(
            questions,
            model,
            db,
            demo.TODAY,
            pause=args.pause,
            checker=_checker(args),
            two_step=args.two_step,
        ):
            results.append(result)
            print(
                f"[{len(results)}/{len(questions)}] {result.outcome}, {result.seconds:.1f} s:"
                f" {result.question}",
                file=sys.stderr,
            )
    except ModelError as error:
        print(error, file=sys.stderr)
        return 2
    name = model.model + (f", checked by {args.checker}" if args.checker else "")
    name += ", two-step on" if args.two_step else ""
    text = ask_evaluation.report(results, name)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(f"Written to {args.out}", file=sys.stderr)
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    print(text)
    return 0


def _brief(args: argparse.Namespace) -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    db = open_read_only(_demo_db(args.db))
    findings = morning.brief(db, demo.TODAY)
    print(morning.as_text(findings, demo.TODAY))
    if args.sql:
        for finding in findings:
            print(f"\n{finding.title}\n  {finding.sql}")
    return 0


DOCS = Path("samples/docs")
ROUTED_SETS = ("questions", "questions-heldout", "questions-user", "questions-user-2")
VECTORS = Path(".aurora/doc-vectors.json")


def _vectors(args: argparse.Namespace) -> Vectors | None:
    if args.search == "words":
        return None
    return _store(args)


def _store(args: argparse.Namespace) -> Vectors:
    if qdrant_store.wanted():
        return qdrant_store.QdrantVectors(embedder(args.embedder), qdrant_store.connect())
    return Vectors(embedder(args.embedder), VECTORS)


def _docs_ask(args: argparse.Namespace) -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    chunks = load_docs(args.docs)
    try:
        found = search(chunks, args.question, args.search, _vectors(args), args.top)
        got = answer(args.question, found, chat_model(args.model))
    except ModelError as error:
        print(error, file=sys.stderr)
        return 2
    if not isinstance(got, DocAnswer):
        print(got.reason)
        return 1
    print(f'{got.text}\n\n"{got.quote}"\n{got.source.title} / {got.source.section}')
    return 0


def _docs_eval(args: argparse.Namespace) -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    chunks = load_docs(args.docs)
    questions = docs_evaluation.load_questions(args.questions)
    try:
        if args.search_only:
            vectors = None if args.search == "words" else _vectors(args)
            methods = ["words"] if vectors is None else ["words", "meaning", "both"]
            text = docs_evaluation.search_report(questions, chunks, methods, vectors)  # type: ignore[arg-type]
        else:
            model = chat_model(args.model)
            results = []
            for result in docs_evaluation.run(
                questions, chunks, model, args.search, _vectors(args), top=args.top
            ):
                results.append(result)
                print(
                    f"[{len(results)}/{len(questions)}] {result.outcome}, {result.seconds:.1f} s:"
                    f" {result.question}",
                    file=sys.stderr,
                )
            text = docs_evaluation.report(results, model.model, args.search, args.top)
    except ModelError as error:
        print(error, file=sys.stderr)
        return 2
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(f"Written to {args.out}", file=sys.stderr)
    print(text)
    return 0


def _route_eval(args: argparse.Namespace) -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    samples = Path("samples")
    data_sets = [samples / f"{name}.json" for name in ROUTED_SETS]
    cases = route_eval.load_cases(
        data_sets, samples / "doc-questions.json", labelled=samples / "route-fresh.json"
    )
    model = chat_model(args.model)
    results = []
    try:
        for result in route_eval.run(cases, model):
            results.append(result)
            mark = "right" if result.sent == result.case.belongs else "wrong"
            print(
                f"[{len(results)}/{len(cases)}] {mark}, {result.seconds:.1f} s:"
                f" {result.case.question}",
                file=sys.stderr,
            )
    except ModelError as error:
        print(error, file=sys.stderr)
        return 2
    text = route_eval.report(results, model.model)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(f"Written to {args.out}", file=sys.stderr)
    print(text)
    return 0


def _log(args: argparse.Namespace) -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    print(journal.summary(journal.read(args.file)))
    return 0


def _serve(args: argparse.Namespace) -> int:
    import uvicorn

    from aurora.web import create_app

    rules = None
    if not args.no_docs:
        vectors = _store(args)
        rules = Library(load_docs(args.docs), vectors)
    app = create_app(
        chat_model(args.model),
        _demo_db(args.db),
        demo.TODAY,
        args.journal,
        _checker(args),
        library=rules,
    )
    print(f"Open http://localhost:{args.port} in your browser. Ctrl+C stops it.", file=sys.stderr)
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aurora")
    commands = parser.add_subparsers(dest="command", required=True)

    read = commands.add_parser("read", help="read an invoice image")
    read.add_argument("image", type=Path)
    read.add_argument("--model", help="model name (default: gemma3:4b on Ollama)")
    read.set_defaults(run=_read)

    measure = commands.add_parser("eval", help="measure the reader on invoices with known answers")
    measure.add_argument("folder", type=Path)
    measure.add_argument("--model", help="model name (default: gemma3:4b on Ollama)")
    measure.add_argument("--limit", type=int, help="only the first N invoices")
    measure.add_argument(
        "--pause", type=float, default=1.0, help="seconds to rest between invoices"
    )
    measure.add_argument("--out", type=Path, help="write the report to this file")
    measure.add_argument("--details", type=Path, help="write expected and read values here")
    measure.set_defaults(run=_eval)

    question = commands.add_parser("ask", help="ask the demo company a question in Turkish")
    question.add_argument("question")
    question.add_argument("--model", help="model name (default: gemma3:4b on Ollama)")
    question.add_argument("--db", type=Path, default=DEMO_DB, help="where the demo database lives")
    question.add_argument("--timing", action="store_true", help="also print where the time went")
    question.set_defaults(run=_ask)

    ask_measure = commands.add_parser("ask-eval", help="measure the assistant on known questions")
    ask_measure.add_argument(
        "questions", type=Path, nargs="?", default=Path("samples/questions.json")
    )
    ask_measure.add_argument("--model", help="model name (default: gemma3:4b on Ollama)")
    ask_measure.add_argument(
        "--db", type=Path, default=DEMO_DB, help="where the demo database lives"
    )
    ask_measure.add_argument("--limit", type=int, help="only the first N questions")
    ask_measure.add_argument("--pause", type=float, default=0.5, help="seconds to rest in between")
    ask_measure.add_argument("--out", type=Path, help="also write the report to this file")
    ask_measure.set_defaults(run=_ask_eval)
    for command in (question, ask_measure):
        command.add_argument(
            "--two-step",
            action="store_true",
            help="let a question be split into two queries (measured separately, off by default)",
        )

    summary = commands.add_parser("brief", help="what needs attention today, no model involved")
    summary.add_argument("--db", type=Path, default=DEMO_DB, help="where the demo database lives")
    summary.add_argument("--sql", action="store_true", help="also print the query behind each")
    summary.set_defaults(run=_brief)

    log = commands.add_parser("log", help="what was asked from the page, and how it went")
    log.add_argument("file", type=Path, nargs="?", default=JOURNAL)
    log.set_defaults(run=_log)

    serve = commands.add_parser("serve", help="open the page where you can ask questions")
    serve.add_argument("--model", help="model name (default: gemma3:4b on Ollama)")
    serve.add_argument("--db", type=Path, default=DEMO_DB, help="where the demo database lives")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument(
        "--host",
        default="127.0.0.1",
        help="address to listen on; a container needs 0.0.0.0 to be reached from outside",
    )
    serve.add_argument(
        "--journal", type=Path, default=JOURNAL, help="where each question asked is written"
    )
    serve.add_argument(
        "--no-docs", action="store_true", help="answer from the records only, no house rules"
    )
    serve.add_argument("--docs", type=Path, default=DOCS, help="folder of markdown files")
    serve.add_argument("--embedder", help="Ollama embedding model (default: bge-m3)")
    serve.set_defaults(run=_serve)

    routing = commands.add_parser("route-eval", help="measure where questions are sent")
    routing.add_argument("--model", help="model name (default: gemma3:4b on Ollama)")
    routing.add_argument("--out", type=Path, help="also write the report to this file")
    routing.set_defaults(run=_route_eval)

    docs_question = commands.add_parser("docs-ask", help="ask the house rules a question")
    docs_question.add_argument("question")
    docs_question.set_defaults(run=_docs_ask)
    docs_measure = commands.add_parser("docs-eval", help="measure the search and the answers")
    docs_measure.add_argument(
        "questions", type=Path, nargs="?", default=Path("samples/doc-questions.json")
    )
    docs_measure.add_argument(
        "--search-only", action="store_true", help="only how well the passages are found, no model"
    )
    docs_measure.add_argument("--out", type=Path, help="also write the report to this file")
    docs_measure.set_defaults(run=_docs_eval)
    for command in (docs_question, docs_measure):
        command.add_argument("--model", help="model name (default: gemma3:4b on Ollama)")
        command.add_argument("--docs", type=Path, default=DOCS, help="folder of markdown files")
        command.add_argument(
            "--search",
            choices=["words", "meaning", "both"],
            default="meaning",
            help="how passages are found; 'words' needs no embedding model",
        )
        command.add_argument(
            "--top",
            type=int,
            default=1,
            help="how many passages the model is shown; 1 gave no confident wrong answers",
        )
        command.add_argument("--embedder", help="Ollama embedding model (default: bge-m3)")

    for command in (question, ask_measure, serve):
        command.add_argument(
            "--checker",
            help="a second, larger model that says whether the calculation answers the question",
        )

    args = parser.parse_args(argv)
    return int(args.run(args))


if __name__ == "__main__":
    raise SystemExit(main())
