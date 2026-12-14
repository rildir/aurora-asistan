# Aurora Asistan

Ask a company's records a question in plain Turkish and get the number, with what was measured
and the query that produced it.

It runs on your own computer with [Ollama](https://ollama.com) and a small open model. Nothing
leaves the machine. The company in the demo, Aurora Dağıtım, is made up.

This is an early version that I'm building in the open.

## How it works

The model never writes SQL. That was the first decision, because a model that writes SQL can
invent a table, join the wrong way and return a number that looks fine.

1. Code looks up what it can know for sure. The period ("bu ay", "kasım") and any stored value
   the question names ("Bursa mağazası", "düğün") are read by lookup.
2. The model picks a plan from a fixed list. One measure out of 12, and how to slice it.
3. Code checks the plan against that list and mends what the lookup proves wrong.
4. Code builds one read-only SELECT and runs it.
5. The answer says what it measured, for which period and filter, and shows the query.

If a question is outside the list, or asks to change data, it says so and answers nothing.

## How well it works

`gemma3:4b` on a laptop GPU, about 1 second per question.

| | My main set | My second set |
| --- | --- | --- |
| Answered right | 43 of 47 | 25 of 25 |
| Wrong with no warning | 1 | 0 |
| Refused though it could answer | 3 | 0 |
| Refused when it should | 4 of 4 | 3 of 3 |

Read these with care. I wrote both sets, and I tuned the system while looking at the first one. I
have not tested it yet with questions written by someone else, and that is the number that will
matter. The four runs that led here, including the one where my fixes made things worse, are in
[docs/eval](docs/eval).

What it still gets wrong is choosing the measure. It does not know that "alışveriş" means revenue,
for example.

## Try it

You need Python 3.11 or newer and Ollama.

```
ollama pull gemma3:4b
pip install -e ".[dev]"
aurora serve
```

Then open http://localhost:8000. The demo database is built on first run.

From the terminal:

```
aurora ask "Bu ay hangi mağaza en çok ciro yaptı?"
aurora ask-eval
```

The tests need no model:

```
pytest
```

## What's next

- [x] Demo company with a year of data
- [x] Plans, the query builder and its checks
- [x] Two question sets and a command that measures the assistant
- [x] A page to ask from
- [ ] Questions written by other people
- [ ] A morning summary: low stock, overdue invoices, price jumps
- [ ] A larger model, measured the same way
- [ ] Questions about documents as well as data

## The invoice reader

The project started as an invoice reader. It is still here (`aurora read`) but parked. The first
full run was bad, and most invoices in Turkey arrive as e-invoice XML that needs no reading. The
notes are in [docs/eval/README.md](docs/eval/README.md).

Notes on why I made each choice are in [docs/decisions](docs/decisions).

## License

MIT
