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
2. The model picks a plan from a fixed list. One measure out of 13, and how to slice it.
3. Code checks the plan against that list and mends what the lookup proves wrong.
4. Code builds one read-only SELECT and runs it.
5. The answer says what it measured, for which period and filter, and shows the query.

If a question is outside the list, or asks to change data, it says so and answers nothing.

## How well it works

`gemma3:4b` on a laptop GPU, about 1 second per question.

| | Typed by a user | My main set | My second set |
| --- | --- | --- | --- |
| Answered right | 11 of 12 | 46 of 47 | 25 of 25 |
| Wrong with no warning | 1 | 1 | 0 |
| Refused though it could answer | 0 | 0 | 0 |
| Refused when it should | none in this set | 3 of 4 | 2 of 3 |

Read these with care. All three sets have been looked at and tuned against. When a person typed
four more questions right after this run, none came back right, and all four came back with a
confident number. Each asked for something the list cannot express, and the model reached for the
nearest measure instead of saying so. That is the open problem, and the notes on it are in
[docs/eval](docs/eval), next to every run that led here, including the ones where my fixes made
things worse.

One of those four asked how many customers bought this month and got the number of orders. The
list has a measure for that now. Measured again the next morning, it answers that one. The other three still come back with a
confident number ([notes](docs/eval/2026-12-15-ask-the-morning-after.md)).

## The morning summary

Some things nobody thinks to ask. `aurora brief` looks for them with fixed queries and no model,
so it is right every time.

```
13 Aralık 2026 sabahı, bakılması gereken 4 konu

3 ürün asgari stoğun altında
  - Streç film 50 cm: 0 rulo kaldı, asgari 45
  ...
3 faturanın tutarı siparişiyle uyuşmuyor
  - Fatura 2230 (Şahin Kafe 12, 13 Aralık 2026): fatura 6.724,20 TL, sipariş 5.724,20 TL, fark 1.000,00 TL
  ...
```

It checks stock below the minimum, overdue invoices, purchase prices that rose 10% or more in 90
days, and invoices that do not match their orders. `aurora brief --sql` prints the query behind
each one.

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
aurora brief
aurora log
```

`aurora log` shows what was asked from the page: what got answered, what was refused and why,
and where the code had to correct the plan the model picked. The file stays on your machine, in
`.aurora/questions.jsonl`.

The tests need no model:

```
pytest
```

## What's next

- [x] Demo company with a year of data
- [x] Plans, the query builder and its checks
- [x] Two question sets and a command that measures the assistant
- [x] A page to ask from
- [x] A journal of every question asked from the page
- [ ] Questions written by other people, taken from that journal
- [x] A morning summary: low stock, overdue invoices, price jumps, invoices that do not add up
- [x] The summary on the page, as the slip printed when the day opens
- [ ] Follow-up questions ("bunların toplamı?"). For now it says it has no memory of the last answer
- [ ] A larger model, measured the same way
- [ ] Questions about documents as well as data

## The invoice reader

The project started as an invoice reader. It is still here (`aurora read`) but parked. The first
full run was bad, and most invoices in Turkey arrive as e-invoice XML that needs no reading. The
notes are in [docs/eval/README.md](docs/eval/README.md).

Notes on why I made each choice are in [docs/decisions](docs/decisions).

## License

MIT
