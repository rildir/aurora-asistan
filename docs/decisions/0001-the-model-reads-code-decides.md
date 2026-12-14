# 1. The model reads, code decides, a person approves

Date: 2026-12-14

## What happened

Before writing any code, the smallest local vision model that fits a 6 GB laptop GPU
(`gemma3:4b`, through Ollama) was asked to read one clean, computer-generated invoice
(`samples/invoices/kzr-2026-0001.png`) into JSON.

| | |
| --- | --- |
| Fields read correctly | both tax numbers, date, order number, 3 lines (name, quantity, unit, price, total), subtotal, VAT, amount payable |
| Read wrong | invoice number: `KZR2020600004871` for `KZR2026000004871` |
| Read almost right | seller name: `á` for `â` |
| Speed, model already loaded | about 61 tokens a second on an RTX 4050 Laptop GPU |
| First call | about a minute, almost all of it loading the model |

A second run gave the same wrong invoice number. The error is systematic, not noise.

This is one invoice. It is an observation that shaped the design, not a measurement of accuracy.
The measurement is the 50-invoice test set on the roadmap.

## Decision

1. A model's answer is never posted as read. It is parsed into a strict schema, then checked by
   code that uses only arithmetic and published formats.
2. A failed check marks a field for the person who approves. Nothing is posted without approval.
3. Reading the same image twice and comparing is **not** used as a safeguard: the same model makes
   the same mistake twice.

## What this costs

- Checks only catch what has a rule. A misread product name has none.
- An invoice number misread *within* the right year would still pass. A second reader (OCR) for
  long digit strings will be tried on the test set and kept only if it measurably helps.

## Not chosen

- **A larger model.** It does not fit the GPU, runs partly on the CPU and is slower. Whether it is
  more accurate is unknown until the test set exists.
- **A cloud model.** The point of the project is that invoices do not leave the machine.
