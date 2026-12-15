# The second look, this time by the larger model

15 December 2026. `gemma3:4b` picks the plan, `gemma3:12b` only says whether the finished
calculation is what the question asked for. Same four sets, same laptop.

| | Small model alone | With the larger model checking |
| --- | --- | --- |
| My main set, answered right | 46 of 47 | 45 of 47 |
| My second set, answered right | 25 of 25 | 25 of 25 |
| Typed by a user, answered right | 11 of 12 | 10 of 12 |
| Questions with no answer, refused | 8 of 10 | 9 of 10 |
| Wrong with no warning, all sets | 4 | 3 |
| Seconds per question | 1.5 | about 4 |

Yesterday the small model did this check on itself and threw out half of the right answers. The
larger model throws out 2 of 82.

## What it caught

- tutarsızlık olan ciro var mı → "no calculation of mine answers this, the nearest was total
  revenue". This has been answered with total revenue in every run until now.

## What it did not catch

- faturası kesilmemiş etkinliğimiz var mı → open receivables, and the check said yes. An invoice
  that was never issued and an invoice that was never paid are close enough in words to pass.
- The two answers that are wrong in shape passed too: one total where a list was asked, a list
  where one total was asked. The check looks at what was measured more than at how it was cut.

## What it threw out that was right

- en az para kazandıran 5 düğünü sırala → the five weddings with the least venue revenue, which is
  the answer.
- Ayçiçek yağının aylara göre ortalama alış fiyatı? → the average purchase price by month, which
  is the answer.

I cannot tell from here why it said no to these two. Both descriptions are long, and that is a
guess, not a finding.

## Is it worth it

One confident wrong answer fewer, two right answers lost, and two and a half seconds on every
question. On these numbers it is not a clear gain, and four sets this small cannot settle a
difference of one or two questions either way. It stays in the code as `--checker`, off unless
asked for.

What the two days do show: the same check is useless with a 4b model and close to usable with a
12b one. That is about the model, the prompt changed little.
