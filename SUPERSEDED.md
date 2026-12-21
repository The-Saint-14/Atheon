# What is being replaced, and why (21 Dec 2026)

This branch, `rules-era`, keeps the code as it stood after the second 10-year loop (`loop10b`), so nothing is lost.
Phase 1 is being built on the `phase-1` branch.

## Why change course
Atheon can only get as good as the feedback it learns from, and the feedback was the weak part:
- **The people were not really people.** Each group could only choose from a letter menu (trust A-E, fear A-E, do A-F)
  that hand-written rules fenced in (`allowed()`, `reasons()` in loop.py). They were then trained towards an answer key
  (`lessons()`, `fear_due()`). Atheon learned to please those formulas, not a town.
- **Atheon got one number per draft and never the reason** why it scored low.
- **The judge kept changing.** The people were trained while Atheon was, so Atheon learned from a moving target.
- **Both 10-year runs left no lasting lead** over a town that never heard the voice.

## Not what we want (to be replaced in Phase 1)
| Where | What | Replaced by |
|---|---|---|
| loop.py `TRUST`, `FEAR`, `DO`, `SEEN` | Letter menus for the people's feelings and actions | Free-text reactions, read by a game master |
| loop.py `reasons()`, `allowed()` | Hard rules on what a group may feel | No rules on minds; hard rules only for the physical world (town.py) |
| loop.py `lessons()`, `fear_due()`, `Minds.teach_people`, `PEOPLE_DRIFT`, the `people` adapter | Training the people towards an answer key | People change through memory and generations only (no weight training, for now) |
| loop.py `live()`: `burned`, `shut`, the 25-year reset formula | Scripted disappointment and generations | Memory of what came of things; children inherit a summary |
| loop.py `group_prompt()`, `WHO` | One-shot prompt with a 6-line memory | Personas with memory summarised over time (idea taken from DeepMind's Concordia) |
| loop.py `settle()` | Letters turned into numbers | The game master's reading of what each group does |
| loop.py `year()` | The heard speech is always draft 1, scored on one reaction | Each speech heard several times so one roll does not decide it |
| loop.py `--alone`, `lasting()`, `carry()` | Kept: the go-dark measures still apply | — |

## Redundant (found by the ponytail audit, about 250 lines)
- learn.py: the 17 Dec trial code (`reaction`, `outlook`, `scores`, `speak`, `weigh`, `compare`, `run`, `moment`)
  and its flags (`--stay`, `--train`, `--compare`, `--context`, `--before`, `--speaker`, `--listener`, `--years`, `--tries`).
- gpu_check.py: a one-off Colab measurement, done.
- learn.py: `judge()` and `yes()` batch the same way; one helper would do.
- learn.py: `IDEA_WORDINGS`, `ACT_WORDINGS` only repeat `CONFIRM`'s questions.
- loop.py: `said["why"]` repeats `think`.

## The Claude-era files (kept for the record, not used by the learning loop)
atheon.py runner and its live page (index.html, start.bat), claude_call.py, history.py, BURN.md. loop.py still imports
`INTRO`, `MISSION`, `heard` and `ledger` from atheon.py, and town.py uses valley.py, so those stay.

## Still good and carried into Phase 1
town.py and valley.py (the physical world), the clerk and its tested questions in learn.py, Atheon's THINK / SAY / REMEMBER,
the go-dark scoring and keepers / written records, RULES.md's measures, the Colab running notes.
