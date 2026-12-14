# Assistant evaluation: gemma3:4b, third run

14 December 2026, after reading stated periods in code and dropping invented filter values.

| | Main set (47 + 4) | Held-out set (25 + 3) |
| --- | --- | --- |
| Answered right | 41/47 (87%) | 25/25 (100%) |
| Answered wrong, silently | 3 | 0 |
| Refused though answerable | 3 | 0 |
| Rightly refused | 4/4 | 3/3 |
| Seconds per question | 1.1 | 1.2 |

Earlier runs on the main set: 34/47, then 31/47.

## What is still wrong

All six are the model picking the wrong measure. Nothing in the code can know better.

- [refused] En çok alışveriş yapan 10 müşteri kim? → no measure chosen
- [wrong] Mekanların bu yılki toplam cirosu ne kadar? → shop revenue instead of venue revenue
- [wrong] Hangi mekan daha çok ciro yaptı? → shop revenue instead of venue revenue
- [refused] Aurora Bahçe'nin ağustos cirosu ne kadar? → shop revenue, and Aurora Bahçe is not a shop
- [wrong] Vadesi geçmiş alacağı en yüksek 5 müşteri hangileri? → open receivables instead of overdue
- [refused] En çok alım yaptığımız tedarikçi hangisi? → stock instead of purchases

## How far to trust the held-out number

Not as far as 100% sounds.

- I wrote those questions myself, in the same plain style as the main set.
- I saw its failures once, in the second run, and one fix (periods) was partly prompted by them.
  It is no longer untouched.
- 25 questions is few.

The next honest test is questions written by someone else, in their own words.
