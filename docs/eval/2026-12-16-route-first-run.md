# Routing, first run: nothing from the records went to the rules, but 7 rules went to the records

16 December 2026. `gemma3:4b`, one call per question, 0.6 seconds each. The 117 questions are every
question in the sets that has an answer: 85 for the records and 32 for the rules.

| Belongs to | Sent to the records | Sent to the rules |
| --- | --- | --- |
| the records (85) | 85 | 0 |
| the rules (32) | 7 | 25 |

110 of 117 went where the answer is. The model gave a usable answer every time.

## What went wrong

Seven rule questions went to the records:

- Şeker çuvalını geri alıyor muyuz?
- Aurora Köşk kaç kişi alıyor?
- Bir ürünün minimum stoğu nasıl hesaplanıyor?
- Tedarikçilere haftanın hangi günü sipariş geçiyoruz?
- Depo ne sıklıkla sayılıyor?
- Tarihi yaklaşan gıda ürünlerini ne yapıyoruz?
- Bir müşteriyi toptancı saymamız için ne kadar alışveriş yapmış olması lazım?

They share one thing. Each names something that also lives in the records (şeker, stok, depo,
müşteri, tedarikçi), and the question asks how the house does it, not how much. The model follows
the noun.

## Why this is the cheaper mistake

An unclear question goes to the records on purpose, so the router leans that way. A rule question
that lands there is usually refused by the data path ("not recorded"). A records question that
landed on the rules would have been refused too, but the page would have shown a rule slip with a
quote, which looks more sure than it is. I have not measured what the data path does with these
seven. It may refuse them, or it may answer one with a number. That is the next thing to check.

## What this does not show

- The questions are mine, and the router's ten examples were written to stay out of them. Still, I
  wrote both, so the real rate on a stranger's questions will be lower.
- 32 rule questions is a small base. One question is three points.
- A first run. I have not changed the prompt yet.
