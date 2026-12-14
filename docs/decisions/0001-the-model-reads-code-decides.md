# 1. The model reads, code checks, a person approves

14 December 2026

## What I tried

Before writing code I wanted to see how well a small local model reads an invoice. I used
`gemma3:4b` through Ollama because it fits a 6 GB laptop GPU. The invoice was a clean generated
image, `samples/invoices/kzr-2026-0001.png`.

| | |
| --- | --- |
| Read correctly | both tax numbers, date, order number, all 3 lines, subtotal, VAT, amount payable |
| Read wrong | invoice number, `KZR2020600004871` instead of `KZR2026000004871` |
| Nearly right | seller name, `á` instead of `â` |
| Speed with the model loaded | about 61 tokens per second on an RTX 4050 laptop GPU |
| First call | about a minute, mostly loading the model |

A second run gave the same wrong invoice number.

This is one invoice, so it is not an accuracy number. The real number will come from the
50-invoice test set.

## What I decided

1. The model's answer is never saved as it is. It goes into a strict schema and then through
   checks that only use arithmetic and known formats.
2. A failed check marks the field for the person who approves. Nothing is saved without approval.
3. I don't read the same image twice to compare. The model made the same mistake both times, so
   two matching answers prove nothing.

## Weak spots

- A check needs a rule. A misread product name has no rule.
- If the invoice number is misread but the year part is still right, it passes. I will try OCR as
  a second reader for long numbers and keep it only if the test set shows it helps.

## What I didn't pick

- A bigger model. It doesn't fit the GPU, so it would be slower. I don't know yet if it reads
  better.
- A cloud model. Invoices should not leave the machine.
