# Assistant evaluation: gemma3:4b, second run

14 December 2026, after the first round of fixes. It got worse on the main set.

| | Main set (47 + 4) | Held-out set (25 + 3) |
| --- | --- | --- |
| Answered right | 31/47 (66%), was 34/47 | 21/25 (84%) |
| Answered wrong, silently | 6 | 1 |
| Refused though answerable | 10 | 3 |
| Rightly refused | 4/4 | 3/3 |

## What my fixes broke

- **The made-up-month guard.** I removed any month the question does not name. But the model writes
  "bu ay" as month 12 and "geçen ay" as month 11, which is right, and I threw those away. Four
  questions that were right became silently wrong. This is the worst kind of change: it turned
  correct answers into wrong ones with no warning.
- **The same guard had a bug.** "Aylara göre ..." came back as period "ay" with no month, the guard
  skipped it, and the query refused. Seven refusals.
- **Taking "ay" out of the filter choices.** The model used to write a month as a filter. With that
  choice gone it wrote a filter anyway, under another dimension, with a value like "yok" or
  "melek". Three refusals.

## What I take from it

I changed eight things at once and measured once, so I could not tell which change did what until
I read every line. One change, one measurement.
