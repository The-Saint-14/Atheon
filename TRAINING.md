# How Atheon's weights change (`train.py`)

| Piece | What we use | Why |
|---|---|---|
| Where the change lives | **QLoRA**: Qwen3.5 9B frozen in 4 bits, small learned matrices beside every linear layer (rank 16) | Fits one free 16 GB GPU. Small ranks are reported to match full fine-tuning for reinforcement learning |
| What a lesson is | **Leave-one-out policy gradient (RLOO)**: 4 speeches to the same town, each against the mean of the other 3 | Our scores are noisy, and this kind was reported to stand noise better than learning only from the best speech (RAFT) |
| How far one round goes | **One pass** over each round, gradient size capped at 1 | A second pass with PPO-style clipping was built and tried: it cost about as much time as gathering new speeches, which teach more |
| What holds him near himself | **A KL pull towards the untrained model** | The first try drifted far in 7 years without getting better |
| How big the change is | Four fixed sizes: 0, 0.5, 1, 2 times the usual. In one run **a rule** picks (gentle in the first and last quarter, usual between; one size less when a town's scores lie within luck, 2 points; none past a drift of 0.10). In the other **Atheon picks** after seeing his marks | Letting him pick is the user's idea (23 Dec 2026). The question gives no hint which size is wise |

**Not used:** full fine-tuning (does not fit); DoRA (slower, and small gains are not our problem); PiSSA and LoftQ (better starting points for long training
on much data); DPO (keeps only which speech was better, not by how much); RAFT (easily misled by lucky scores); prompt tuning and memory alone (not a change of the model's weights).

**What Atheon sees:** when picking a size, his marks for the last rounds: trust, fear, hands, unfinished answers, overall score, distance from where he began.
That is a separate question outside any town. In a town he still sees only what someone standing there would, and he is never told how marks are made.

**What counts as success:** the final exam. New towns, no memory, best weights against no learned weights. The best weights are picked on other towns.
