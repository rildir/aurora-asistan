# Four more questions nobody had seen

14 December 2026, `gemma3:4b`, typed into the page after the sixth run.

| Question | What came back | Verdict |
| --- | --- | --- |
| tutarsızlık olan ciro var mı | total revenue, all time | wrong |
| bu siparişlerin her biri farklı müşterilerden miydi? | order count for each customer | wrong |
| bu ay kaç tane müşteri bizimle çalıştı | number of orders this month | wrong |
| faturası kesilmemiş etkinliğimiz var mı | open receivables | wrong |

None right, all four answered with confidence. After six runs the three sets I keep score on are
at 11 of 12, 46 of 47 and 25 of 25, and the next four questions from a person went 0 for 4.

## What they have in common

Each asks for something the catalog cannot express, and the model reached for the nearest measure
instead of saying so.

- An inconsistency is not a measure. It needs something that looks for odd values.
- "Bu siparişler" refers to the previous answer. The assistant has no memory of it.
- Counting customers needs a measure that does not exist yet. Orders are not customers.
- Venue bookings have no invoices in these records.

The word list for "not recorded" from the sixth run caught none of these. It cannot: I only listed
what I had already seen go wrong.

## What this says about the design

Picking from a fixed list keeps the numbers themselves correct, and that part held. What it does
not give is a model that knows when the list has nothing to offer. That is the open problem, and
the next thing to work on, before any more measures are added.

Speed on the page is now 1.3 to 1.8 seconds a question, down from 3.5.
