# Aurora Asistan

A local AI assistant for a small ERP. It reads a purchase invoice from a photo, checks what it read
in plain code, and proposes the ledger entry. A person approves before anything is posted.

Everything runs on your own machine with [Ollama](https://ollama.com). No invoice leaves it.

> **Status: early.** The invoice schema and the checks are here and tested. The reader, the ledger
> and the interface are being built in the open, one small step a day. See the roadmap below.

## Why

A vision model reads a clean invoice almost perfectly, and "almost" is the problem. On the first
run of this project, `gemma3:4b` read every amount, both tax numbers and all three lines of a
sample invoice correctly, and swapped two digits of the invoice number. It did it twice in a row.
Nothing in the answer looked wrong.

So the rule this project is built on: **the model reads, code decides whether it can be true, a
person approves.** The swapped digits are caught because an e-invoice number carries its year, and
that year did not match the invoice date. The case is a test in this repo.

## What is checked today

| Check | Catches |
| --- | --- |
| Tax number (VKN) checksum | most misread digits and swaps |
| e-invoice number format and year | misread invoice numbers |
| quantity × unit price = line total | a misread amount in a line |
| lines add up to the subtotal | a missing or misread line |
| subtotal + VAT = amount payable | a misread total |

Each finding names one field and says why, so the approval screen can mark that field.

## Run the tests

```
pip install -e ".[dev]"
pytest
```

## Roadmap

- [x] Invoice schema and checks
- [ ] Reader: photo or PDF to the schema, through Ollama
- [ ] A test set of 50 invoices, with field-by-field accuracy published here
- [ ] Ledger: suppliers, purchase orders, journal entries; matching an invoice to its order
- [ ] Approval screen
- [ ] Questions in plain Turkish over the documents and the data, read-only

## Decisions

Why things are the way they are is written down in [docs/decisions](docs/decisions).

## Data

Every company, tax number and amount in this repository is fictional.

## License

MIT
