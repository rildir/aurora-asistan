# Aurora Asistan

Ask a company's records a question in plain Turkish and get the number, with what was measured
and the query that produced it.

It runs on your own computer with [Ollama](https://ollama.com) and a small open model. Nothing
leaves the machine. The company in the demo, Aurora Dağıtım, is made up.

Everything here is measured on question sets I wrote myself. What it gets wrong is listed below.

## Demo

![A question about the records answered with a number and its SQL, a question about the rules answered with the quoted sentence, and the morning slip](docs/media/aurora-demo.gif)

The answers in this clip are what the page gave on my laptop, with Ollama and `gemma3:4b`. The
assistant works in Turkish. For the clip I translated the questions and the answers into English
and typeset them with the page's own styles. The numbers and the SQL are untouched. It shows the
good cases.
The misses are in the numbers below. Same clip as a video: [docs/media/aurora-demo.mp4](docs/media/aurora-demo.mp4).
The animation is one HTML page, [docs/media/promo/promo.html](docs/media/promo/promo.html).

## How it fits together

One box on the page. The model is used for two small things, picking a plan and quoting a
sentence. Everything around it is code that can be tested without a model.

```mermaid
flowchart TD
    Q["Question in plain Turkish"] --> G{"Asks to change data,<br/>or points at an earlier answer?"}
    G -- yes --> R1["Refused, nothing runs"]
    G -- no --> RT["Router: one model call<br/>records or rules"]
    RT -- records --> L["Code looks up the period<br/>and the stored values"]
    L --> P["Model picks a plan<br/>from a fixed list of 13 measures"]
    P --> M["Code checks and mends the plan"]
    M --> S["One read-only SELECT<br/>on SQLite"]
    S --> A1["Number, what was measured,<br/>and the query"]
    RT -- rules --> F["Search the house rules<br/>by meaning, bge-m3"]
    F --> Y["Model must return the source,<br/>a quote and the answer"]
    Y --> C{"Quote found in the passage,<br/>every number in the source?"}
    C -- yes --> A2["Answer with the quoted sentence"]
    C -- no --> N["Not covered, says so"]
    A1 --> J[("Journal of every question")]
    A2 --> J
    N --> J
    R1 --> J
```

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

Two models on a laptop with a 6 GB GPU. The larger one does not fit on the card.

| | gemma3:4b | gemma3:12b |
| --- | --- | --- |
| My main set, answered right | 46 of 47 | 44 of 47 |
| My second set, answered right | 25 of 25 | 25 of 25 |
| Typed by a user, answered right | 11 of 12 | 9 of 12 |
| Questions with no answer in the data, refused | 8 of 10 | 10 of 10 |
| Wrong with no warning, all sets | 4 | 5 |
| Seconds per question | 1.5 | 20 |

The small model's main set is from a run after one more fix, the larger model was not run again.

Read these with care. I wrote the first two sets and tuned the system against all of them. The
ten questions with no answer include three a person typed without looking at what the system can
do. The small model answers two of those three with a confident number, and has in every run.
The larger model refuses all three, and is worse at everyday wording, because the prompt was
written around the small model's mistakes.

So the open problem is knowing when there is nothing to answer, and so far only a larger model
moves it. With `--checker gemma3:12b` the small model plans and the larger one only says whether
the calculation is what was asked. Measured, that catches one of the two and throws out two right
answers, so it is off by default. Every run is in [docs/eval](docs/eval), including the ones where my own fixes made
things worse.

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

## Questions about documents

Some questions are not about a number. "Toptancı aldığı malı kaç gün içinde geri verebilir?" is
answered by a rule somebody wrote down. `aurora docs-ask` searches the house rules in
[samples/docs](samples/docs) and answers from the passages it finds.

The same idea as with the data: the model has to return the sentence it relied on, word for word,
and code looks for that sentence in the passage. If it is not there, nothing is shown.

Passages can be found by shared words, by meaning (embeddings), or by both merged. Search and
answering are measured apart, so a wrong answer can be traced to the half that caused it.

| | Right passage first | In the top 3 |
| --- | --- | --- |
| By words | 23 of 32 | 27 of 32 |
| By meaning (bge-m3) | 31 of 32 | 32 of 32 |
| Both, merged | 26 of 32 | 30 of 32 |

Meaning alone beat the merge here, so it is the default.

Answering, with the right passage found:

| | gemma3:4b, best passage | gemma3:4b, best three | gemma3:12b, best three |
| --- | --- | --- | --- |
| Answered right | 26 of 32 | 28 of 32 | 30 of 32 |
| Confident wrong answers, all 38 questions | 0 | 2 | 0 |
| Seconds per question | 4 | 2 | 15 |

Showing the small model only the best passage costs two answers and removes every confident
wrong one, so that is the default. Most of what it still misses needs a step of reasoning: that
sugar is food, or that two months falls between 90 and 30 days. The notes are in
[docs/eval](docs/eval/2026-12-15-docs-second-run.md), including the check of mine that threw out
four right answers in the run before.

## One box for both

On the page there is one box. Before anything else the model is asked a single thing: does the
question want a figure from the records or a rule from the documents. "Vadesi geçmiş alacağımız
ne kadar?" goes to the records, "Vadesi geçen faturaya ne kadar faiz işler?" to the rules. If the
model's answer is unclear the question goes to the records. `aurora route-eval` measures how often
a question is sent where its answer is. Measured on 141 questions: 140 went where the answer is. None of the 97 record questions
went to the rules. The first run sent 7 of 32 rule questions to the records, and the records
path answered 4 of those with a confident wrong number. Six new examples and one line in the
prompt fixed all but one (a capacity question), measured on 24 fresh questions written before the
fix. The fresh set is not clean any more and the questions are mine, so the real rate on someone
else's will be lower. Notes: [first run](docs/eval/2026-12-16-route-first-run.md),
[second run](docs/eval/2026-12-17-route-second-run.md).

## Questions that need two queries

"Bu yıl en çok ciro yapan mağazanın vadesi geçmiş alacağı ne kadar?" is two questions: which
store, and then what that store is owed. With `--two-step`, one model call decides whether a
question is like this and splits it. Each half then goes down the usual path. The model never
sees a result. Code takes the one row the first half found, writes its name into the second
half, and afterwards checks that the second query really filtered on that name. If a link is
missing it refuses.

```
aurora ask --two-step "En çok satan ürünün stoğu ne kadar?"
aurora ask-eval samples/questions-two-step.json --two-step
```

Measured with `gemma3:4b`: 14 of 16 two-step questions right, 2 refused, none wrong. The cost
shows on the main set with the splitter on: 45 of 47 instead of 46, and 2.2 seconds a question
instead of 1.1. The first run was much worse (32 of 47), because the splitter also split single
questions. [The note](docs/eval/2026-12-18-two-step.md) has both runs and what changed in
between. It stays off by default and the page does not use it.

## Try it

You need Python 3.11 or newer and Ollama.

```
ollama pull gemma3:4b
ollama pull bge-m3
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
aurora docs-ask "Düğüne iki ay kala vazgeçen çift kaporasını geri alabilir mi?"
aurora docs-eval --search-only
```

`aurora log` shows what was asked from the page: what got answered, what was refused and why,
and where the code had to correct the plan the model picked. The file stays on your machine, in
`.aurora/questions.jsonl`.

It also shows where the time went. Each question is timed step by step (the router, the lookup,
the plan, the query, or the search and the quoted answer), and the log gives the median and the
slow end of every step and how much of the total was spent waiting for a model:

```
Zaman nereye gitti (38 soru)
  adım                          kaç kez   ortanca       %95   pay
  yönlendirme (model)                38    0.41 s    0.62 s   ...
  dönem ve değerleri bulma           31    0.00 s    0.01 s   ...
  plan seçimi (model)                31    0.58 s    0.93 s   ...
  sorguyu kurup çalıştırma           31    0.00 s    0.01 s   ...
```

The figures above only show the shape of the table. I have not measured this on real questions
yet, so there is no number here to quote. `aurora ask --timing "..."` prints the same steps for
one question, and `aurora ask-eval` now writes the table into its report, next to the median and
the 95th percentile of the whole question. The next measured run brings the real figures with it. There is no tracing service behind it: a context variable, a list and a line in the
journal. Outside a recording a step costs nothing.

### With Docker

```
ollama pull gemma3:4b
ollama pull bge-m3
docker compose up --build
```

Then open http://localhost:8000. Ollama stays on your machine, because the models are several GB
and use your GPU. The container reaches it at `host.docker.internal:11434`. The demo database, the
question journal and the document vectors live in a volume, so they survive a restart.

If the page says it cannot reach the model: on Windows and macOS with Docker Desktop this should
just work. On Linux, Ollama has to listen on more than localhost (`OLLAMA_HOST=0.0.0.0 ollama
serve`), or you point the container somewhere else with `OLLAMA_HOST=http://<address>:11434 docker
compose up`. CI builds the image, starts it, opens the page and asks one question with no model
behind it. I have also run it on Windows with Docker Desktop and Ollama on the host, and asked
questions through the page (that is the demo above). Linux with a host Ollama is untested.

### With another model server

Ollama is the default. The same code also talks to any server that speaks the OpenAI chat and
embeddings API (OpenAI itself, vLLM, LM Studio, Ollama's own `/v1`):

```
AURORA_PROVIDER=openai
AURORA_API_BASE=https://api.openai.com/v1
AURORA_API_KEY=...
AURORA_MODEL=<chat model>
AURORA_EMBEDDER=<embedding model>
```

The key is read from the environment and sent only as a header. Every number in this README was
measured with the local models. I have tested this path against a fake server only, not against
a paid API, so I can't say how a hosted model scores on my question sets. Changing the embedder
means the document vectors are built again on the next question.

### With a vector database

The passage vectors live in a JSON file by default. There are 32 passages, and a file with a
loop over it is the right size for that. If you want them in Qdrant anyway:

```
pip install -e ".[qdrant]"
AURORA_VECTORS=qdrant
QDRANT_URL=http://localhost:6333
```

Without `QDRANT_URL` it uses Qdrant's local mode and keeps its files in `.aurora/qdrant`. Each
embedding model gets its own collection. A test checks that it finds the same passages as the
file. The document numbers above were measured with the file, not with Qdrant.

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
- [x] A larger model, measured the same way
- [x] The small model for the plan, the larger one only to say "this has no answer". Measured, not a clear gain
- [x] Questions about documents, with the quoted sentence checked in code
- [x] Search by words, by meaning and by both, measured
- [x] The answers, measured again after the first run's fixes
- [x] One box on the page for both kinds of question
- [x] Routing, measured (140 of 141, second run)
- [x] One command to run it: `docker compose up --build`, Ollama stays on your machine
- [x] A second provider: any server with the OpenAI API. Tested against a fake server, not measured
- [x] Qdrant for the passages as an option. The file stays the default, 32 passages do not need more
- [x] Questions that need two queries, measured (14 of 16, and one question lost on the main set). Off by default
- [x] Where the time goes: every step timed, written to the journal, summed up in `aurora log`
- [ ] The timing table from a day of real questions

## The invoice reader

The project started as an invoice reader. It is still here (`aurora read`) but parked. The first
full run was bad, and most invoices in Turkey arrive as e-invoice XML that needs no reading. The
notes are in [docs/eval/README.md](docs/eval/README.md).

Notes on why I made each choice are in [docs/decisions](docs/decisions).

## License

MIT
