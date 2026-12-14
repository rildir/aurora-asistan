# Assistant evaluation: gemma3:4b, sixth run

14 December 2026, after ranking what the question names, picking the side a value lives on, and
adding everyday wording to the prompt.

| | Typed by a user (12) | My main set (47 + 4) | My second set (25 + 3) |
| --- | --- | --- | --- |
| Answered right | 11 of 12, was 5 | 46 of 47, was 42 | 25 of 25 |
| Wrong with no warning | 1 | 1 | 0 |
| Refused though answerable | 0 | 0 | 0 |
| Refused when it should | none in this set | 3 of 4, was 4 | 2 of 3, was 3 |

## The price of the gain

The assistant answers far more, and it has started answering things it has no data for.

- En kârlı ürünümüz hangisi? → the product with the most revenue. Revenue is not profit.
- Hangi çalışan en çok satış yaptı? → the customer with the most revenue. A customer is not an
  employee.

Both were refused in every earlier run. I told the prompt that "para kazandıran" means revenue,
and the model stretched that to "kârlı". This is the most dangerous kind of answer the system
gives: a confident number for a question the data cannot answer.

## Still wrong

- stok bilgilerini göster → one total for all stock
- Ambalaj kategorisinde bu yıl kaç adet ürün satıldı? → split by product instead of one total

## How much these numbers mean now

All three sets have been looked at and tuned against, the typed one included. They show the
system no longer fails the questions it has seen. They say little about the next person.
