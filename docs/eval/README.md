# Invoice reader, first full run

14 December 2026, `gemma3:4b`, 50 invoices. Full report:
[2026-12-14-gemma3-4b-first-run.md](2026-12-14-gemma3-4b-first-run.md)

## Result

It is bad. No invoice was read fully right.

- Quantities 100%, dates 98%, amounts 78 to 90%.
- Invoice number 32%, order number 36%, seller name 60%.
- 19 of the 50 wrong invoices passed every check. Most of them had a wrong invoice number, order
  number or name, and those have no rule that can catch a plausible mistake.

## What the wrong answers look like

- Digits dropped from long numbers: `DGR20260766019` for `DGR2026200766019`.
- Another field's value in the wrong place: the order number or the word "e-FATURA" as the
  invoice number, the buyer's name as the seller.
- Letters changed in Turkish words: "Akçabaylan" for "Akçağlayan", "Stres filmi" for "Streç film".
- Thousands dot read as a decimal point: `42.646` for `42646.13`.
- The order number left empty on most invoices that have one.

My guess is the image is scaled down before the model sees it, so small print is lost. I have not
tested that yet.

Scoring is strict. A name with one wrong letter counts as wrong.

## What didn't work at all

I also tried `qwen2.5vl:3b`. It read the first invoice, then returned an empty answer for the
other 49. That is a problem in how I call it, not a result about the model, so there is no report
for it.

## Where this stands

Reading invoices from images is parked. In real use most invoices arrive as e-invoice XML and need
no reading. The image reader will come back for documents that only exist on paper, such as expense
receipts, and this run is the number it has to beat.
