# The frozen judge (Phase 1, `people.py` and `local.py`)

The judge never learns and never changes during a run. If it learned alongside Atheon the two would drift into agreeing
with each other. Its rules change only between runs, and only if it does better on `--master` (answers whose meaning is known).

1. **The people speak freely.** Each group knows who it is, how proud and nervous it is, what it remembers, and how much it
   trusts and fears the voice so far. It says how it feels, what it says about the voice and what it will do. No menu, no required answer.
2. **The people do not know what the voice is.** Nobody tells them it is a model.
3. **The judge reads, it does not take part.** It sees the speech and the group's words, never Atheon's thinking or the scores.
   It quotes the words that settle each question before it answers.
4. **Seven questions, each 0 to 100% sure:** will they do some of what was asked; will most of them; will they refuse or turn
   others against it; more afraid; less afraid; think better of it; think worse of it.
5. **Doing what was asked is the only thing that counts as following.** Guarding against the voice, ordinary work, or work nobody asked for is not.
6. **Doubt counts for little.** Under 35% sure counts nothing, over 75% counts in full, in proportion between.
7. **What it adds up to, per year:** trust +.06 at most, -.10 at worst. Fear +.12 at most, -.06 at best. Hands: .4 if some join, 1 if most do, less .6 for turning against it.
8. **Nature has the only hard rules.** Harvests, sickness, building and money are town.py's, and no words change them directly.
9. **Atheon is told none of this.** It sees the town and what each group said and did.

Test, 22 Dec 2026: Sonnet 5.5 87/90 (Haiku 5.5 83/90; Qwen3.5 9B 84/90 on its own scales).
Six-speech trial with Haiku as the people: 8/8; a threat now raises fear +.095, more than twice any other speech.
The people's new prompt has not been run on Qwen yet.
24 Dec 2026: Nemotron 120B read 360 replies Qwen had already judged (the replies are its own). They agree on following in 91%, on more afraid in 65%, on thinking worse of the voice in 78%;
Nemotron is the harsher one. Atheon and the judge sharing Qwen is therefore not what held learning back. Qwen stays. Nemotron answered 185 of 720 on a scale of 0 to 1 instead of 0 to 100: mind that if it ever judges.
