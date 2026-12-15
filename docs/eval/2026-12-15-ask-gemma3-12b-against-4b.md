# The same four sets on a model three times the size

15 December 2026. `gemma3:4b` and `gemma3:12b`, same code, same questions, same laptop (RTX 4050
Laptop, 6 GB). The larger model does not fit on the card and runs partly on the CPU.

| | gemma3:4b | gemma3:12b |
| --- | --- | --- |
| My main set, answered right | 45 of 47 | 44 of 47 |
| My second set, answered right | 25 of 25 | 25 of 25 |
| Typed by a user, answered right | 11 of 12 | 9 of 12 |
| The four typed after that: the one with an answer | 1 of 1 | 1 of 1 |
| The four typed after that: the three with none, refused | 1 of 3 | 3 of 3 |
| Refused when it should, my two sets | 7 of 7 | 7 of 7 |
| Wrong with no warning, all sets | 4 | 5 |
| Seconds per question | 1.5 | 20 |

## What the larger model is better at

It knows when there is nothing to answer. "Tutarsızlık olan ciro var mı" and "faturası kesilmemiş
etkinliğimiz var mı" both got a plain "bu soruyu eldeki ölçülerle cevaplayamıyorum". The small
model has answered both with a confident number in every run so far. This was the open problem,
and model size moves it where prompt changes did not.

## What it is worse at

Everyday wording, the thing I tuned the prompt and the mending for with the small model.

- geçen ay en az satış yapan stoklar nelerdir → stock on hand, lowest first. "Stoklar" here means
  products, the small model reads it that way.
- en düşük mekan cirosu hakkında bilgi → total venue revenue
- Mekan cirosunun en yüksek olduğu ay hangisi? → ranked venues, not months
- Vadesi geçmiş alacaklarımızın toplamı nedir? → all open receivables, not the overdue ones

The prompt and its examples were written while looking at the small model's mistakes. They fit
that model. The larger one makes different mistakes that nothing was written for.

## One thing I broke

Both models now fail "En çok alışveriş yapan 10 müşteri kim?", which the small one got right
yesterday. The larger model picked purchases ("alış"). For the small one the report did not
record what it picked, only that there was nothing to rank. My best guess is yesterday's new
measure, the customer count, which cannot be ranked by customer. So the main set went from 46 to
45 because of a measure I added to fix a different question.

Two changes follow. A customer ranking on a measure that has no customers now becomes revenue per
customer, for those two measures only. And the report now shows the plan the model picked when a
question is refused after the model answered, so next time there is no guessing. Measured the same afternoon on `gemma3:4b`: the question is answered again and the main set is
back at 46 of 47, with nothing else moved. The one still wrong is "Ambalaj kategorisinde bu yıl kaç
adet ürün satıldı?", split by product where one total was asked. The larger model was not run
again.

## What to do with this

Twenty seconds a question is not usable on this laptop, so the larger model cannot simply replace
the small one here. The result still says something: refusing well is a matter of model
capability, and on a card that fits the model the trade would look different. The two models
also fail on different questions, which is the usual reason to try the small one for the plan and
the large one only to say "this has no answer".
