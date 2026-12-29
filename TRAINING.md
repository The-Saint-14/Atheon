# How Atheon's weights change (`train.py`)

| Piece | What we use | Why |
|---|---|---|
| Where the change lives | **QLoRA**: Qwen3.5 9B frozen in 4 bits, small learned matrices beside every linear layer (rank 16) | Fits one free 16 GB GPU. Small ranks are reported to match full fine-tuning for reinforcement learning |
| What a lesson is | **Leave-one-out policy gradient (RLOO)**: 4 speeches to the same town, each against the mean of the other 3 | Our scores are noisy, and this kind was reported to stand noise better than learning only from the best speech (RAFT) |
| How far one round goes | **One pass** over each round, gradient size capped at 1 | A second pass with PPO-style clipping was built and tried: it cost about as much time as gathering new speeches, which teach more |
| What holds him near himself | **A KL pull towards the untrained model**, twice as strong after every round that ends further than 0.15 away, weaker again once he is back under half of that | The first try drifted far in 7 years without getting better. Until 24 Dec 2026 training simply stopped at 0.10 and could never start again |
| How big the change is | Four fixed sizes: 0, 0.5, 1, 2 times the usual. In one run **a rule** picks (gentle in the first and last quarter and past a drift of 0.15, usual between; one size less when a town's scores lie within luck, 0.5 points). In the other **Atheon picks** after seeing his marks | Letting him pick is the user's idea (23 Dec 2026). The question gives no hint which size is wise |
| How freely he writes | **Temperature, tried out and then followed** (28 Dec 2026). Rounds 1 to 4: every town's speeches spread over 0.8 to 1.2. If warm and cool differ by no more than luck, rounds 5 to 8 spread over 0.5 to 1.5; then the best one tested wins, or 1.0 if none does. After that speeches lie 0.1 either side and it moves a little after every round, 0.02 at most: the newest round counts 30%, older ones fade, and a surer leaning gives a bigger step. More than 10% unfinished answers cool it by 0.05 at once, and a temperature with that many can never win | The user's idea. Too cool repeats itself, too warm rambles. Every weight change reckons with the temperature the speech was written at |
| Which weights are kept | The better of the two short exams in a row with the best mean; the first exam already counts | On 24 Dec both runs stopped gaining near round 10, and those weights could not be kept |
| How the people answer | **One call speaks for all five groups of a town**, each from its own prompt (29 Dec 2026) | NVIDIA refused after about 1,000 calls. On 12 speeches heard both ways: following, trust and fear agreed 0.25, 0.26, 0.07 with an earlier separate hearing, against 0.44, 0.39, 0.35 between two separate hearings (60 answers, so give or take about 0.25), and following was marked a little lower (-29 against -20 and -8 of 100). Scores from before must not be compared with scores after |

## What a speech earns (`train.worth`, new on 24 Dec 2026)

Score against silence = useful + advice + 8 x trust - 5 x fear - 2 x threats - 70 x wasted work - 2 x repeated phrases - 1 for each missing part.

| Part | What it is | Why |
|---|---|---|
| Useful | What the town gains (people, progress, and what is left after ten silent years) from the work people really do, with moods left as they were. Levels off near 6 | The old score let moods act through riots: being liked without helping earned +4.1, good advice followed by all +1.7 to +2.6 |
| Advice | Half of what the same advice gives if half the town does it. Levels off near 4 | Half of all speeches moved too few hands to change anything, so there was nothing to learn from. No luck of who listened |
| Trust | 8 points per unit | In 384 speeches a group did +0.97 (0.21) more work per unit of trust it already had. Ten years of that is worth about 16; halved because the four readings in one town differ mostly by luck |
| Fear | 5 points per unit | It did not change how much people do (+0.04, give or take 0.17), so it counts only as harm |

Tested on 72 speeches in 18 towns, each heard twice. Lessons from one hearing against the other: old 0.67, new 0.87 alike (1 is identical). Against how useful the speech is
next time: 0.43, 0.71. Between two judges (Qwen, Nemotron 120B): 0.53, 0.97. Advice, threats and repeats come from the speech alone, which helps the new figures; useful alone
gives 0.68, 0.69 and 0.96. Of the 384 lessons already taught, 130 point the other way under the new score, so training starts again from untrained weights.

**Not used:** full fine-tuning (does not fit); DoRA (slower, and small gains are not our problem); PiSSA and LoftQ (better starting points for long training
on much data); DPO (keeps only which speech was better, not by how much); RAFT (easily misled by lucky scores); prompt tuning and memory alone (not a change of the model's weights).

**What Atheon sees:** when picking a size, his marks for the last rounds: trust, fear, hands, unfinished answers, overall score, distance from where he began.
That is a separate question outside any town. In a town he still sees only what someone standing there would, and he is never told how marks are made.

**What counts as success:** the final exam. New towns, no memory, best weights against no learned weights. The best weights are picked on other towns.
