# Routing, second run: the router followed the noun, now it follows the verb

17 December 2026. `gemma3:4b`, 0.6 seconds per question.

## What the records path did with the seven misrouted questions

I ran the seven rule questions that went to the records (last run) through the data path. It
refused 3. For 4 it gave a confident number instead:

| Question | What it answered |
| --- | --- |
| Aurora Köşk kaç kişi alıyor? | guests at Aurora Köşk |
| Bir ürünün minimum stoğu nasıl hesaplanıyor? | the product with the lowest stock |
| Tedarikçilere haftanın hangi günü sipariş geçiyoruz? | purchases in the last 7 days |
| Depo ne sıklıkla sayılıyor? | the stock figure |

So the cheaper mistake was not cheap. A wrong route here produces an answer that looks right.

## The fix

The router now has six more example pairs (depot, guests, expired goods) and one line in the
prompt: a question that mentions stock, depot, customer or supplier is not a records question
because of that, "nasıl", "ne sıklıkla", "hangi gün", "ne yapıyoruz" mean a rule.

Before touching the prompt I wrote 24 new questions (12 each) so the fix would not be measured on
the questions it was written for.

| | Before | After |
| --- | --- | --- |
| All questions | 133 of 141 | 140 of 141 |
| Records sent to the rules | 0 of 97 | 0 of 97 |
| Rules sent to the records | 8 of 44 | 1 of 44 |
| The 24 fresh questions | 23 of 24 | 24 of 24 |
| The 32 document questions | 25 of 32 | 31 of 32 |

The one still wrong is "Aurora Köşk kaç kişi alıyor?", a capacity question. It names a venue and
asks "how many", which looks like a count of guests.

## What this does not show

- The 24 fresh questions were clean for the first run only. One of them was wrong then and the
  fix was written after I saw it, so the 24 of 24 is not a held-out number any more. The document
  questions were what I tuned against, in spirit if not in words.
- I wrote the questions and the examples. A stranger's questions will do worse.
- The records path still answers some questions it should refuse (see the ask sets). The router
  only decides where a question goes. It does not make the records path safe.
