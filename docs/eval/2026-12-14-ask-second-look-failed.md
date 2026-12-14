# A second look before answering: tried, measured, removed

14 December 2026, `gemma3:4b`.

The idea: after the plan runs, ask the model one more yes or no question. "The user asked this,
the system calculated that. Does the calculation answer the question?" On a no, refuse and say
what was calculated.

| | Before | With the second look |
| --- | --- | --- |
| Four questions it must refuse | 0 of 4 refused | 4 of 4 refused |
| My main set, answered right | 46 of 47 | 21 of 47 |
| Typed by a user, answered right | 11 of 12 | 1 of 12 |
| My second set, answered right | 25 of 25 | 14 of 25 |
| Wrong with no warning, all sets | 4 | 0 |
| Seconds per question | 1.1 | 1.6 |

It refused the four bad answers, and it refused half of the good ones with them. "Bu ay toplam
ciromuz ne kadar?" with the calculation "Satış cirosu, Aralık 2026, tek bir toplam" got a no.

## What I got wrong

I assumed judging an answer is easier than producing one, so a model that plans badly could still
check well. For this model that is false. It is not telling good from bad. It is saying no most of
the time, and the four it "caught" were caught by that habit, not by judgement.

Zero silent mistakes looks like the goal. An assistant that answers less than half of what it
could is not one anybody keeps using, so this is not a trade worth making.

## What happens to it

Reverted. The four questions stay as a set, `samples/questions-user-2.json`, and the assistant
fails all four again.

Worth trying before giving up on the idea: the same check done by a larger model, while the small
one keeps planning. And fewer "no" examples in the check's prompt, which had three against two.
