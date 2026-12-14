# Assistant evaluation: gemma3:4b, fifth run

14 December 2026, after adding single bookings as something to rank.

| | Typed by a user (12) | My main set (47 + 4) |
| --- | --- | --- |
| Answered right | 5 of 12, was 4 | 42 of 47, was 43 |
| Wrong with no warning | 3 | 2 |
| Refused though answerable | 4 | 3 |

Being able to rank single bookings fixed one question. The model used it once and ignored it
three times.

## A pattern in the silent mistakes

Three of the five are the same slip: the model asks for "the lowest 5" and names nothing to rank.

- en az para kazandıran 5 düğünü sırala → sort asc, limit 5, no grouping
- en düşük mekan cirosu hakkında bilgi → sort asc, limit 1, no grouping
- Vadesi geçmiş alacağı en yüksek 5 müşteri hangileri? → sort desc, limit 5, no grouping

The query then returns one total and the page shows it as the answer. A plan like that makes no
sense, and code can see it without knowing what the question meant.
