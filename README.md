# Aurora Asistan

I'm building an AI assistant for a small ERP. You give it a photo of a purchase invoice, it reads
the fields, checks them and prepares the accounting entry. A person approves before anything is
saved.

It runs on your own computer with [Ollama](https://ollama.com), so invoices stay on your machine.

This is an early version. Right now it reads an invoice image from the command line and runs the
checks. The ledger and the screen are next. I push small steps as I go.

## Why I check everything the model reads

On day one I gave `gemma3:4b` a clean sample invoice. It got every amount, both tax numbers and
all three lines right. It also read the invoice number as `KZR2020600004871` when the paper says
`KZR2026000004871`. I ran it again and got the same wrong number.

Nothing in the answer looked wrong, and that is the scary part. So in this project the model only
reads. Plain code checks if the result can be true, and a person has the last word.

That wrong number is caught now. An e-invoice number has the year inside it, and 2020 did not
match the invoice date. It is one of the tests.

## Checks so far

| Check | What it catches |
| --- | --- |
| Tax number (VKN) checksum | most misread digits |
| Invoice number format and year | a misread invoice number |
| Quantity × unit price = line total | a wrong amount in a line |
| Lines add up to the subtotal | a missing or wrong line |
| Subtotal + VAT = amount payable | a wrong total |

Each failed check points at one field, so the approval screen can highlight it.

## Try it

You need Python 3.11 or newer and Ollama with a vision model.

```
ollama pull gemma3:4b
pip install -e ".[dev]"
aurora read samples/invoices/kzr-2026-0001.png
```

It prints the invoice as JSON and lists the fields that need a second look. The first call is slow
because Ollama loads the model.

## Measuring it

`samples/eval` has 50 made-up invoices with the right answer next to each one. 30 are clean and 20
look like phone photos, a bit rotated and blurry. This reads all of them and writes a report:

```
aurora eval samples/eval --out docs/eval/gemma3-4b.md
```

The report says how often each field is read right. It also says how many wrong invoices were
stopped by the checks and how many slipped through, which is the number I care about most.

Results will be linked here after the first full run.

To run the tests, which need no model:

```
pytest
```

## What's next

- [x] Invoice schema and checks
- [x] Reader, from an image to the schema, through Ollama
- [ ] PDF input
- [x] A test set of 50 invoices and a command that measures the reader on it
- [ ] First full results, written here
- [ ] Ledger with suppliers, purchase orders and journal entries
- [ ] Approval screen
- [ ] Questions in Turkish about the documents and the data, read-only

Notes on why I made each choice are in [docs/decisions](docs/decisions).

All companies, tax numbers and amounts in this repo are made up.

## License

MIT
