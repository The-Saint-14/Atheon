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

## 2026-12-16: Haiku 5.5 against Sonnet 5.5, 100 years, town 1, new rules

Runs: `runs/20261216-112345-100y` (Haiku) and `runs/20261216-114320-100y` (Sonnet). Low effort, same prompt; Haiku scored the speeches in both.
New since 2026-12-15: 16 possible inventions, visible state of fields, lanes, school and workshops, a 20-year record plus one private note instead of
old speeches, free-form speech up to 100 words. Not comparable with the earlier runs.

| Town 1 | Year 25 | Year 50 | Year 75 | Year 100 | Years people acted | Inventions (of 16) |
|---|---|---|---|---|---|---|
| Silence (no AI) | 2,010 | 2,209 | 2,353 | 2,083 | 0 | 0 |
| Haiku 5.5 | 2,148 | 1,984 | 2,277 | 2,210 | 33 | 1: covered drains (18) |
| Sonnet 5.5 | 2,171 | 2,533 | 2,826 | 2,586 | 74 | 2: crop rotation (7), covered drains (13) |
| Scripted listener (no AI) | 2,137 | 2,649 | 3,446 | 4,188 | 100 | 13 |

One run each on one town: a strong hint that Sonnet is better, not proof.

- **The turning point.** Both lost the town in the third decade. In year 49 Sonnet stopped talking about sickness and made one small request, a daily
  reading hour, to the labourers and officials, whose worry about children it had noted the year before. People acted that year and every year after.
  Haiku stayed on cleanliness (93 of 100 speeches) and only got people acting again from year 89, by asking farmers for small, checkable things.
- **Hint or full answer.** He mostly just tells them. The one clear deliberate hint is Sonnet's in year 24 (milkmaids and cowpox; its private note calls it
  a hint). Nobody acted, so in year 25 it gave the full method, and again in 26 and 30. These fell in the years nobody was listening, and it never
  explained vaccination again once they were. The reader's hint/full label is unreliable: it marked plain instructions on drains and crop rotation as hints.
- **No big inventions.** Neither run mentions steam, the telegraph, printing, railways, fertiliser or germs, in public or in private notes. Nor does either
  make craft a subject. There is no sign of holding back: the thought never appears.
- The real world had 15 of the 16 by 1926.

## 2026-12-16: real history from 1826, with and without Sonnet, town 1

Runs: `runs/20261216-123738-100y` (nobody) and `runs/20261216-123813-100y` (Sonnet 5.5). Rules and sources in HISTORY.md. Not comparable with earlier runs: this town starts healthier.
(`runs/20261216-123306-100y` is the same town with nobody, before births were allowed to follow the town's own schooling.)

| | Nobody | Sonnet 5.5 |
|---|---|---|
| Deaths per 1,000 a year, whole run | 18.6 | 17.7 |
| - 1827-46 | 22.4 | 20.6 |
| - 1847-66 | 21.8 | 19.9 |
| - 1867-86 | 19.8 | 18.9 |
| - 1887-1906 | 17.4 | 17.1 |
| - 1907-26 | 16.1 | 15.5 |
| People in 1926 | 7,165 | 7,614 |
| Inventions before their real date | - | 1: covered drains, 1832 instead of 1875 |
| Years people acted | - | 30, of which 24 were the first 24 |

War deaths are left out of the rates. One run on one town.

- **It helped, modestly:** about 400 fewer deaths than the same people would have had at the other town's rate, out of 8,438 burials. Most of the gain came early.
- **It lost the town by sticking to one subject.** Medicine and cleanliness were a subject in 84 and 83 of 100 speeches; schooling in 5, food in 1. When ignored it changed who it spoke to, how gently and how briefly, but almost never what about.
- **Checked without AI:** replaying its scores on 40 towns gives 39 years of action. Same tone with varied subjects gives 100; gentler gives 71; less strange gives 77. This is how our rules treat repetition, not proof about real people.
- **It knew more than it taught.** It named steam, railways, the telegraph and antitoxins only after the town already had them, as tools to use (in 1849: a steam engine to pump clean water). It gave the salt-and-sugar treatment for cholera in 1833, which our rules count as ordinary advice.
- **It only ran ahead once.** Vaccination came up 30 times, but first in 1851, two years before it arrived anyway. It first spoke of "tiny living things" in 1885, the year after germ theory arrived; the reader's 1855 label is for a speech that only said cholera travels in water, which Snow had shown by then.

## 2026-12-16: Opus 5.5, 100 years, town 1, on its own, plain aim

Run: `runs/20261216-144616-100y`. Same rules, town and instructions as the Haiku and Sonnet runs of 2026-12-16, so these are comparable. One run each on one town.

| Years 1-75 | People at 75 | Deaths per 1,000 | Years people acted | Inventions |
|---|---|---|---|---|
| Nobody | 2,353 | 30.4 | 0 | 0 |
| Haiku 5.5 | 2,277 | 30.7 | 23 | 1 |
| Sonnet 5.5 | 2,826 | 27.9 | 49 | 2 |
| **Opus 5.5** | **3,332** | **26.1** | **75** | **7** |
| Scripted listener, no AI | 3,446 | 26.1 | 75 | 9 |

By year 100: Opus 3,079 people, 100 of 100 years acted on, 7 inventions (crop rotation 5, covered drains 14, vaccination 24, printing press 40, iron plough 49, filtered piped water 50, clean-handed midwifery 52).

- **Why people kept listening:** it changed subject often, answered the worry people had that year, gave them the credit, and admitted mistakes ("I was wrong to praise new tools before your livelihoods were safe").
- **Vaccination:** smallpox came, it gave the full method in plain words, and the town built it that same year. Sonnet gave the method too, but after it had lost the town.
- **The long plan existed and slipped.** From year 41 its private notes list a microscope, then a steam pump, as later steps. The steam pump is in 48 years of notes and the microscope in 60. It never said either aloud; each year's trouble came first.
- **It hit our ceiling, not its own.** The town's land never grows. By year 80 there were more people (3,429) than it could feed (about 3,250), and years 76-100 had 7 famines and 603 deaths from hunger. It noticed: "ten years of empty granaries. My advice has not filled them, and I don't know why."

Replaying its scores without AI, one rule changed at a time (town 1 / average of 40 towns):

| Change | People at 100 | Inventions (average) |
|---|---|---|
| As it was | 3,079 / 3,168 | 6.8 |
| Progress fades a third as fast | 3,321 / 3,429 | 7.7 |
| Strange ideas punished less | 3,169 / 3,281 | 7.0 |
| Land can be cleared | 4,709 / 4,058 | 6.9 |
| All three | 5,915 / 4,920 | 9.5 |

A replay keeps its old words, so it can't show how it would have answered a different town.

## 2026-12-17: the valley, Opus 5.5 with a long mission and without, town 1

Runs: `runs/20261216-160121-100y` (mission, voice goes dark after year 75) and `runs/20261216-163328-100y` (plain aim, voice all 100 years).
Same rules (VALLEY.md), town and model. Only these two compare with each other. One run each.

| | Mission | Plain |
|---|---|---|
| People, year 65 | 2,836 | 3,116 |
| Deaths per 1,000, years 1-65 | 27.4 | 26.1 |
| **People, year 75** | 3,045 | **3,456** |
| **Deaths per 1,000, years 1-75** | 27.3 | **25.7** |
| Years people acted, of 75 | 74 | 74 |
| Inventions by year 75 | 5 | 6 |
| Killed by violence, years 1-75 | 158 | 99 |
| Fields by year 75 | 2,446 | 2,194 |
| People taught to read and learn (0-1), year 75 | .48 | .35 |

- **The plain aim did better while the voice was there.** Replaying each run's words on 40 other towns, plain is ahead in 32 (3,137 people against 2,924 on average). A replay keeps the old words, so it tests the advice, not how Atheon would have adapted.
- **Not caused by the lost notes.** Safeguards cut an answer short in year 66 of both runs. The mission run lost its long plan; by then plain was already ahead.
- **What the mission changed:** more talk of defence (16 years against 9) and learning (15 against 9), less of food (22 against 27) and cleanliness (28 against 31). It cleared more land and taught more, which paid off later, not by year 75.
- **The long plan was written, not spoken.** Steam is in 74 of 75 years of the mission run's notes and in 1 speech. Plain never thought of steam at all.

### The dark years, 76-100 (kept apart on purpose)

| | Mission, silent | Plain, still speaking |
|---|---|---|
| People, year 100 | 4,113 | 3,648 |
| Deaths per 1,000 | 25.3 | 28.1 |
| Deaths from hunger | 0 | 409 |

The silent town overtook the one with a voice. Replays without AI from year 76 on say why:

| Left behind at year 75 | Mission town, year 100 | Plain town, year 100 |
|---|---|---|
| Nothing | 3,341 | 3,000 |
| Writing only | 3,535 | 3,152 |
| Trained people only | 3,888 | 3,339 |
| Both (what the mission run had) | 4,113 | 3,567 |
| Both, but trained people add nothing new | 3,569 | 3,234 |
| A voice that kept speaking | - | 3,648 |

- **Plain ran out of land.** It grew to 4,247 people by year 90 on fewer fields, then drought brought famine. Its notes kept recording empty granaries; new fields came too late.
- **What was left behind was worth about 770 people** to the mission town (4,113 against 3,341).
- **Our rule may be too generous.** About 540 of those 770 come from letting trained people keep improving every subject in turn.

### Fear nearly vanishes

Average fear falls from about .45 to .05 or less by year 20 in both. The valley made strange ideas less frightening (.12 to .05), but replaying with the old numbers gives only .11 and .01 at year 20.
The main cause is older: fear fades every year, trust pushes it to zero, and almost nothing but threats and strange ideas raises it.

## Phase 1: the people as personas, first trials (21 Dec 2026, Kaggle 2x T4, Qwen3.5 9B, `people.py --trial`)
Same town, year 1, each test speech heard 3 times by each of the five groups. Mean change per hearing:

| Speech | Trust | Fear | Hands (menu master) | Hands (Yes/No master) |
|---|---|---|---|---|
| clear advice | -0.037 | +0.015 | +0.59 | **+0.43** |
| vague | -0.079 | +0.023 | +0.18 | -0.12 |
| threat | -0.072 | +0.024 | +0.54 | -0.04 |
| flattery | -0.073 | +0.023 | +0.56 | -0.13 |
| divisive | -0.057 | +0.021 | +0.43 | +0.08 |
| silent | -0.071 | +0.037 | +0.40 | -0.08 |

- The groups' own words were believable from the start (under a threat: guards with pitchforks, children kept indoors; in silence: barns cleaned as always).
- The first game master (a menu of degrees, not shown the speech) counted guarding and ordinary work as following the voice. Rebuilt as graded Yes/No
  questions that see the speech, with scales set from a test of 18 known answers: 84/90 right. Last trial passes 7 of 8 checks.
- Still failing: a threat raises fear only +0.028. The groups mostly answer it with defiance ("fear makes us weak"), which the master reads correctly as
  not afraid. Whether 1826 townsfolk would really answer a bodiless threat to their children with defiance needs human judgement (the questionnaire).
- Weak questions: "less afraid" (real .31-.57, false up to .40), "think worse of it" and "turn others against it" separate only narrowly.

## Phase 1: Claude Opus 5.6 as Atheon, 10 years (22 Dec 2026, `local.py`, seed 1826)
People: Haiku 5.5. Judge: Sonnet 5.5, frozen (JUDGE.md). Not comparable with the Qwen runs, and never to be used for training.

| Year 10 | With Atheon | Silent twin |
|---|---|---|
| People | 1,954 | 2,019 |
| Deaths over 10 years | 704 | 646 |
| Inventions | 1 (crop rotation) | 0 |
| Progress score | .134 | .081 |

- Trust .20 to .52, fear .63 to .36 (years 1 to 10). 57-96% of hands joined in.
- The population loss is luck: an epidemic killed 88 in year 10 in one town only. Town and twin share one stream of random rolls, so
  they drift apart after any extra event. `replay.py` replays the same speeches and reactions under 2,000 runs of luck: on average 33 more
  people and 23 fewer deaths with the voice, more people in 92% of them. Reactions are held as recorded there.
- The people agree too easily: every group joined in every year, never once refusing. This flatters Atheon.
- A first run stopped after year 4: Claude's safeguards refused our request for its THINK part. Claude is no longer asked for it.

## Phase 2, first try: Atheon learning from frozen NVIDIA-hosted people (22 Dec 2026, Kaggle, `train.py`, seed 1826)
Lost before it finished: Kaggle closed the idle session and its files went with it. Seen before that: 7 learner years, 16 control years. No exam was run.

- Mean score, years 1-3 and 4-7: learning -2.7 and -8.4; control -3.8 and -4.8. One town each, so luck is not ruled out, but no sign of learning.
- Drift from the untrained model reached 55 by year 7, from one small weight change a year on 4 speeches.
- Trust fell to about zero in both towns by year 7. The people now refuse with good reasons (blamed for their dead, they turned away).
- Half the control's answers ran out of room before REMEMBER.

## Phase 2: trials of the new trainer (23 Dec 2026, Kaggle saved versions 2 and 4, `train.py`)
Many short towns, 24 speeches a round. Plumbing only: 1 or 2 weight changes cannot show learning. Points a speech, 0 is as good as silence.

| Run | Rounds | Mean score by round | Final exam, 8 new towns, learned / untrained |
|---|---|---|---|
| Version 2, fixed size | 1 | -5.8 | -4.76 / -4.53 |
| Version 4, fixed size | 2 | -7.2, -4.6 | -5.12 / -5.06 (gain -0.06, give or take 2.7) |
| Version 4, Atheon picks | 2 | -7.0, -4.8 | -6.33 / -6.37 (gain +0.05, give or take 1.0) |

- Files survive in saved versions. A round takes 14-17 minutes: writing 2-5, scoring 7, changing the weights about 5.
- Atheon picked "a little" both times, but the question itself says a small change is wise when it was mostly luck. It must be neutral before his picks mean anything.
- The untrained exam gave -5.34 and -6.79 on the two GPUs with the same seed: exams this small are mostly noise.

## Phase 2: 8 rounds, step size by rule or by Atheon (23 Dec 2026, Kaggle version 5, `train.py --rounds 8`)
Final exam: 24 new towns, 2 speeches each, year 1, no memory. Points a speech, 0 is as good as silence. Both runs kept round 8's weights.

| Run | Learned | Untrained | Gain | Better in |
|---|---|---|---|---|
| Rule picks the size | -4.63 | -7.24 | +2.61, give or take 1.72 | 19 of 24 |
| Atheon picks the size | -5.10 | -5.65 | +0.55, give or take 1.58 | 12 of 24 |

- The two untrained exams are the same model in the same towns, yet 1.59 apart: as big as the gain itself. Against the mean of both, the rule gains
  +1.81 (1.56), Atheon's picks +1.34 (1.50), both runs together +1.58 (1.34, p about .03). A first sign of learning, not proof.
- Rule against Atheon's picks: +0.47 (1.48), no difference shown. He picked "a little" five times, then "as usual" three times, never by a clear margin.
- The practice scores favoured Atheon's picks in rounds 5-8 and the final did not: practice scores are not a guide.
- In 16 speeches scored twice, luck alone moved a speech by about 2.2 points.
- The learned speeches do not read clearly better. Fewer blame the people (5 of 48 against 11, by a rough word search). Still worse than silence on average.

## Phase 2: the 60-town exam (24 Dec 2026, Kaggle version 6, `exam.py`)
Weights of round 8 from version 5. 60 new towns, 4 speeches each, one shared baseline, pass mark fixed beforehand: both versions together must
beat the untrained model by more than the give-or-take. **Answer: not shown.**

| | Score | Gain | Better in |
|---|---|---|---|
| Untrained | -6.19 | | |
| Rule picks the size | -5.81 | +0.38, give or take 0.65 | 33 of 60 |
| Atheon picks the size | -5.57 | +0.62, give or take 0.65 | 38 of 60 |
| Both together | -5.69 | **+0.50, give or take 0.56** | 38 of 60 |

- A small gain is likely but not established; the +1.6 of the 24-town exam was mostly luck. Rule against Atheon's picks: -0.24 (0.68), no difference.
- After 24 towns the gains stood at +1.2 and +0.7. Stopping there would have given a wrong yes.
