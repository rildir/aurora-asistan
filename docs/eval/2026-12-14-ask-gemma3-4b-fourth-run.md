# Assistant evaluation: gemma3:4b, fourth run

14 December 2026, after one change: two rules in the prompt about venues and overdue receivables.

| | Main set (47 + 4) | Held-out set (25 + 3) |
| --- | --- | --- |
| Answered right | 43/47 (91%) | 25/25 (100%) |
| Answered wrong, silently | 1 | 0 |
| Refused though answerable | 3 | 0 |
| Rightly refused | 4/4 | 3/3 |

Main set over the day: 34, 31, 41, 43 of 47.

## What the one change did

- Fixed four: the three venue questions and the overdue one.
- Broke one: "Ambalaj kategorisinde bu yıl kaç adet ürün satıldı?" now comes back split by product
  instead of as one total. The numbers add up to the right answer, but it is not what was asked,
  so it counts as wrong. A prompt change moves things it was not aimed at.

## Still not right

- [refused] En çok alışveriş yapan 10 müşteri kim? → no measure chosen
- [refused] En çok alım yaptığımız tedarikçi hangisi? → no measure chosen
- [refused] Aurora Bahçe'nin ağustos cirosu ne kadar? → shop revenue chosen, Aurora Bahçe is a venue
- [wrong] the Ambalaj question above

## Where I stop

I have now looked at the main set four times and shaped the system around it. Squeezing out the
last four would be fitting the test, not improving the assistant. The numbers that count from here
are questions written by other people.
