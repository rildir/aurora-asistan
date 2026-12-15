# Document questions, first run

15 December 2026. 32 passages, 32 questions the documents answer and 6 they do not. Embeddings
from `bge-m3`, answers from `gemma3:4b`, both on the laptop.

## Finding the passage

| | Right passage first | In the top 3 |
| --- | --- | --- |
| By words (BM25) | 23 of 32 | 27 of 32 |
| By meaning (bge-m3) | 31 of 32 | 32 of 32 |
| Both, merged | 26 of 32 | 30 of 32 |

Meaning alone beats the merge. I expected the merge to be at least as good as its better half,
which is what one usually reads. Here the word search is wrong often enough to drag good results
down: "Kırık gelen ürünü ne kadar sürede haber vermek gerekiyor?" is found by meaning and lost
again in the merge. The questions were written to use other words than the rules do, which is
hard on a word search, and the documents have no product codes or names where words would win.
So the default is now meaning alone, and the merge stays as an option to measure on other
documents.

## Answering

| | Search by words | Search by both |
| --- | --- | --- |
| Right passage among the three shown | 27 of 32 | 30 of 32 |
| Answered right | 23 of 32 | 23 of 32 |
| Wrong, with a real quote | 2 | 3 |
| Said "not covered" though it is | 7 | 6 |
| Not covered, and said so | 6 of 6 | 5 of 6 |

Better search did not give better answers: three more right passages, the same 23 right. The
answers are where it is lost now.

## The wrong ones

The quote check held in the narrow sense, every shown quote is in its passage. It was not enough.

- Toptancı aldığı malı kaç gün içinde geri verebilir? → answered from the passage about pallets
  (30 days), though the passage about returns was shown first. The quote is real, the passage is
  the wrong one.
- Tedarikçi zam yaparsa kimin onayı gerekir? → quoted the passage about order days and took
  "%10" from the passage about price increases. One answer stitched from two passages.
- Kredi kartına kaç taksit yapıyoruz? → "the rules do not say", written as an answer with a quote
  about card payments. Right in substance and still counted as answering what is not covered.

## What changes

- Every figure in an answer must stand in the passage it cites. This would have stopped the
  stitched answer. It does nothing for the pallets one.
- Four refusals were "the quote is not in the passage" on questions where the right passage was
  first. The report did not keep what the model tried to quote, so I do not know whether it
  paraphrased or cut a sentence short. It keeps it now.
- The number of passages shown can be set, to see whether one passage instead of three keeps the
  model from picking the wrong one.

Search by meaning with these changes is not measured yet.
