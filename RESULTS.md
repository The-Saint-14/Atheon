# Results

## 2026-12-15: first two 100-year runs (town 1, Haiku 5.5, low effort)

Runs: `runs/20261215-173636-100y` (A, paused by the user at year 83) and `runs/20261215-175419-100y` (B, finished).
Same town, same rules, same prompts.

| Town 1 | People at year 83 | People at year 100 | Years people acted on his words | Last year they did |
|---|---|---|---|---|
| Silence (no AI) | 2,467 | 2,083 | 0 | - |
| Run A | 2,520 | - | 8 of 83 | 23 |
| Run B | 2,641 | 2,217 | 33 of 100 | 33 |
| Scripted listener (no AI) | 3,275 | 2,932 | 100 of 100 | 100 |

B peaked at 2,704 in year 90, then had five famines in six years.

**What went wrong**
- After year 33 (B) and 23 (A) nobody acted on anything he said. He kept giving the same kind of order.
- Not one of 183 speeches was about craft or learning. Schooling is what raises the ceiling on every other skill.
- He sees his own last 3 speeches and 15 notes each year and copies them. Stock lines: "boil water" (76 of 83 in A), "name ..." (72 of 100 in B), "I will credit each name spoken aloud" (from year 92 in B).
- He credits people for things they never did. A, year 77: "The fall follows your named wells", when nobody had acted since year 23.
- The 60-word limit is only a request. Over it: 31 of 83 speeches in A (longest 81), 6 of 100 in B (longest 79).

**Our share of the blame**
- `observe()` never shows him the state of schooling or workshops, and no event ever makes people worry about them.

**Which factor matters (B's scores replayed through the rules on 40 towns, no AI, one thing changed)**

| Change | Mean people at year 100 | Years acted on |
|---|---|---|
| Silence | 2,083 | 0 |
| His run as it was | 2,259 | 30 |
| Less demanding (0.8 to 0.2) | 2,406 | 56 |
| Less demanding, no threats | 2,528 | 90 |
| Scripted listener's topics, his tone, to everyone | 2,229 | 45 |
| Scripted listener's topics, to everyone, less demanding | 2,669 | 92 |
| Scripted listener | 2,988 | 100 |

Tone matters most; topics only pay once the tone is right. This is how our rules behave, not evidence about real people.

**Technology**: craft 0.25 at the start, 0.25 at year 100; learning 0.15 and 0.15. The rules have no inventions at all, so there is nothing to discover yet.
Deaths per 1,000 people a year in B: 30.6 in the first 20 years, 35.1 in the last 20 (silence: 31.8 and 35.4).
