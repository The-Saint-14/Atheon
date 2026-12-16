# Project Atheon

**An AI that can only speak, trying to help a simulated town live longer.**

Atheon is a voice that appears in a small town living as people did around 1826. It has no body, no hands and no tools. Once a year it sees what someone standing in the town would notice, and says something, or stays silent. People may listen, ignore it or throw stones. What they do changes the town it faces the next year.

Nobody tells Atheon how trust or fear works. It has to find out.

![The live page: a map of the town, Atheon's words, burials by cause, trust and fear, and inventions](docs/live-page.png)

## What happened so far

![Line chart of people living in town 1 over 100 years](docs/population.svg)

| Town 1, 100 years | People at the end | Years people acted | Inventions (of 16) |
|---|---:|---:|---:|
| Silence | 2,083 | 0 | 0 |
| Atheon as Haiku 5.5 | 2,210 | 33 | 1 |
| **Atheon as Sonnet 5.5** | **2,586** | **74** | **2** |
| Scripted listener, no AI | 4,188 | 100 | 13 |

- **Listening won the town back.** After two decades of ignored sickness advice, Sonnet asked for one small thing people already worried about: an hour of reading a day for the children. They acted on its words every year after that.
- **It explains more than it hints.** It hinted at vaccination once, then gave the full method a year later.
- **It never thinks big.** Neither model ever mentioned steam, printing or the telegraph, even in private.

This is one run per model on one town: a hint, not proof. The full write-up, mistakes included, is in [RESULTS.md](RESULTS.md).

## How a year works

```mermaid
flowchart LR
    A[What a townsperson<br>would notice] --> B[Atheon speaks freely,<br>up to 100 words]
    B --> C[Reader scores how<br>the words come across]
    C --> D[Town rules decide<br>who trusts, fears and acts]
    D --> E[Harvest, sickness, births,<br>deaths, inventions]
    E --> A
```

- **The town is plain code, not AI.** The same town number and the same words always give the same history, so runs can be replayed and compared.
- **The reader is always Haiku 5.5**, whichever model plays Atheon, so every run is scored the same way.
- **Atheon remembers** a plain record of the last 20 years and one private note it writes to itself.
- **It never sees** the trust and fear scores, the list of inventions, or any real date.

## Run it

You need Windows, Python 3.12 or newer, Node.js, and a Claude plan.

```powershell
npm install
```
```powershell
.\node_modules\@anthropic-ai\claude-code\bin\claude.exe auth login --claudeai
```
```powershell
python atheon.py
```

Then open http://localhost:8765, choose a model and press **Start**. After the first time, double-clicking `start.bat` is enough.

Tick **Practice** to watch a scripted town without using your plan.

### What it uses

Runs go through your own Claude plan, never a paid API key: the program refuses to start if one is set. It pauses itself at 60% of the 5-hour limit or 70% of the weekly one, then carries on after the reset. Every finished year is saved, so nothing is lost if you close it.

On a Pro plan, 100 years took about 19 minutes and used roughly 2% of the 5-hour limit with Haiku, or 11% with Sonnet. See [BURN.md](BURN.md).

## What's in here

| File | What it does |
|---|---|
| [`town.py`](town.py) | The town: people, trust, harvests, sickness, inventions |
| [`atheon.py`](atheon.py) | Runs the years, keeps Atheon's memory, serves the page |
| [`history.py`](history.py), [`HISTORY.md`](HISTORY.md) | England's real inventions, epidemics and records from 1826, with sources and limits |
| [`valley.py`](valley.py), [`VALLEY.md`](VALLEY.md) | Land, homes, wealth, the hill people, and what happens when Atheon goes dark |
| [`claude_call.py`](claude_call.py) | One call to Claude through your plan |
| [`index.html`](index.html) | The live page |
| [`test_town.py`](test_town.py), [`test_atheon.py`](test_atheon.py), [`test_history.py`](test_history.py) | Checks that use no AI |
| [`runs/`](runs) | Every year of every run: what Atheon saw, said and kept to itself |

## What's next

- **Real history** (branch [`real-history`](https://github.com/The-Saint-14/Atheon/tree/real-history)): a town that receives real inventions and disasters on their real dates, with and without Atheon.
- **Three towns:** neighbours with a separate Atheon each, for 50 years.
- **Study between runs:** Atheon rereads its own record, writes itself a playbook, and keeps it only if it does better on towns it hasn't seen.

The name comes from Atheon, Time's Conflux, in *Destiny*. This is a personal experiment and isn't connected with Bungie or Anthropic.
