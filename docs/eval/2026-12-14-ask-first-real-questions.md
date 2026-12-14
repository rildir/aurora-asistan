# The first questions I did not write

14 December 2026, `gemma3:4b`. Twelve questions typed into the page by a person trying it for the
first time, in his own words: lower case, no question marks, "para kazandıran" for revenue.

| | |
| --- | --- |
| Answered right | 4 of 12 |
| Wrong with no warning | 3 |
| Refused though the data could answer | 5 |

On my own two sets the same build scored 43 of 47 and 25 of 25. This is the gap I wrote about in
the third run, and it is bigger than I expected.

## What went wrong

- **Single records.** "En az para kazandıran 5 düğün" asks for five weddings. The catalog could
  only total or group them, so the model returned the total for all weddings. Same for "en çok
  kazandıran düğün hangisiydi", which came back as the venue with the most revenue.
- **Everyday wording.** "En çok satan 5 ürün", "en az satış yapan ürünler" were refused. My sets
  say "ciro" and "adet"; a person says "satan" and "para kazandıran".
- **A vague question got a confident answer.** "En düşük mekan cirosu hakkında bilgi" returned
  the grand total.

## What the person wanted

"I want to ask about the things I can't see on the screens, not the ones I can." Totals by branch
are already on a report. Which wedding earned least is not.

## Also found

Every answer took about 3.5 seconds on the page, against 1.1 in the evaluation. The page opens a
new connection per question and the address was "localhost".

These twelve are now `samples/questions-user.json`. Where the wording allows two readings, both
are accepted.
