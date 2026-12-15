# The morning after: one of the four fixed, three still answered

15 December 2026, `gemma3:4b`, after adding a measure that counts customers.

| | The four typed questions | My second set (25 + 3) |
| --- | --- | --- |
| Answered right | 1 of 1 | 25 of 25 |
| Wrong with no warning | 0 | 0 |
| Refused when it should | 0 of 3 | 3 of 3, was 2 |

## What moved

- bu ay kaç tane müşteri bizimle çalıştı → 62 customers, right. Yesterday it was the number of
  orders, because nothing in the list counted people.
- Hangi çalışan en çok satış yaptı? → refused. The word list for things the records do not hold
  was written after the sixth run and this is its first measurement.

## What did not

- tutarsızlık olan ciro var mı → total revenue
- bu siparişlerin her biri farklı müşterilerden miydi? → the new customer count
- faturası kesilmemiş etkinliğimiz var mı → open receivables

The second one got worse in a way worth noting. A new measure gave the model one more nearby
thing to reach for. Adding to the list fixes the question it was added for and widens the
target for every question that has no answer.

## What I did about them

The first is not a measure at all, it is something to go and look for. That became the morning
summary (`aurora brief`), which does find the three invoices that do not match their orders.
Asking the question in words still gets total revenue.

The second is a question about the previous answer. The assistant reads each question alone,
so it now says that and answers nothing. This is a check on the wording ("bu siparişler",
"bunların", "yukarıdaki"), written after seeing one example. It is not measured on the model
yet, and I expect it to miss phrasings I did not think of.

The third is untouched. The honest state of "knowing when there is nothing to answer" is still
0 of 3 on questions a person typed without looking at the list.
