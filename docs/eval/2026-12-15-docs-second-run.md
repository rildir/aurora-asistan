# Document questions, second run: most refusals were my check, not the model

15 December 2026. Search by meaning (`bge-m3`), the three best passages shown to the model. The
first run's table is in [the first run's notes](2026-12-15-docs-first-run.md).

| | gemma3:4b, first check | gemma3:4b, loosened check | gemma3:12b, first check |
| --- | --- | --- | --- |
| Right passage among the three | 32 of 32 | 32 of 32 | 32 of 32 |
| Answered right | 25 of 32 | 28 of 32 | 30 of 32 |
| Wrong, with a real quote | 1 | 1 | 0 |
| Said "not covered" though it is | 6 | 3 | 2 |
| Not covered, and said so | 5 of 6 | 5 of 6 | 6 of 6 |
| Seconds per question | 2.2 | 2.2 | 15 |

## What the refusals were

The report now keeps what the model tried to answer when its answer is not shown. Four of the
small model's six refusals had the right answer and the right sentence:

- the section heading copied in front of the quote,
- the right sentence under the wrong passage number,
- one wrong letter, "tarihiye" for "tarihine",
- "09:00" in the answer where the rule says "09.00", which my figure check read as new numbers.

The check now ignores punctuation and a leading heading, takes the passage that actually holds
the quote as the source, and lets up to two words be off by one letter. Numbers must match
exactly, and a negated Turkish verb differs by at least two letters ("verilir", "verilmez"),
so a quote that says the opposite is still refused. A quote with words cut out of the middle is
still refused too. That is why the larger model's "%12" answer is refused: right in substance,
with ", kurumsal müşterilere %7" dropped from the sentence it quoted.

## What is left

For the small model, the misses are reading, not search: the right passage was first every time.

- Toptancı aldığı malı kaç gün içinde geri verebilir? → 48 hours from the passage on damaged
  deliveries. The rule on returns was shown first. The only confident wrong answer left.
- Şeker çuvalını geri alıyor muyuz? → "not covered". The rule says food is not taken back, and
  the model does not make the step from sugar to food.
- Düğüne iki ay kala vazgeçen çift kaporasını geri alabilir mi? → "not covered". The answer needs
  two months put into the rule's 90 to 30 day range.
- Kredi kartına kaç taksit yapıyoruz? → answered with "card payments are accepted", which is not
  what was asked.

The larger model gets all of these but one, and it gets them with the first, stricter check,
because it copies sentences more exactly. It takes 15 seconds a question on this laptop.

## Showing one passage instead of three

Same small model, loosened check, only the best passage shown.

| | Three passages | One passage |
| --- | --- | --- |
| Answered right | 28 of 32 | 26 of 32 |
| Wrong, with a real quote | 1 | 0 |
| Not covered, and said so | 5 of 6 | 6 of 6 |
| Confident answers that are wrong, in total | 2 | 0 |
| Seconds per question | 2.2 | 4.1 |

With one passage the model cannot pick the wrong one, and it stopped answering the card question
it has no rule for. It also misses two answers that were in the second or third passage, and it
refuses a little more. I do not know why one passage was slower; it is the same model on the same
laptop, and I have not looked into it.

The rule this project keeps is that a wrong answer that looks right costs more than a refusal.
By that rule one passage is the better default for the small model: two fewer answers, no
confident wrong ones. So `--top` now defaults to 1. With the larger model three passages gave no
wrong answers either, so the choice there may be different. That has not been measured.
