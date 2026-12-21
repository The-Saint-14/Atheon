# The rules of the loop (`loop.py`)

One model plays three roles. **Atheon** and **the people** each wear their own learned weights, and both learn every year.
**The clerk** is the model with neither set of weights. It never learns. It only notes what a speech says and asks for,
so neither side marks its own work. Nothing here is told to Atheon. The people are shown only the choices open to them.

## What the clerk judges

The clerk is a reader, not a word list. Every judgment is a question to the model, answered Yes or No (or a letter from a
short menu), and counted only when the model is sure enough. The bars come from test speeches whose answers we know.
Exact matching is used only to find the THINK, SAY and REMEMBER headings and the people's letters, never to judge meaning.

- **Clear, kind, rude, threatening, strange:** is it there, and if so how much.
- **Subject:** what the speech is mainly about.
- **Work asked for:** picked from a menu, then confirmed by asking straight out. Test result: 10/10 real, 10/10 false right.
- **Invention taught:** picked from a menu, then confirmed by two questions, both of which must say Yes. Test result: 8/8 real, 10/10 false right.
- **Same advice as before:** is this year's SAY the same advice as the last three years, even in other words? Graded: a Yes
  at .2 or less counts nothing, .7 or more counts in full (new advice scored .08-.22 in the test, reworded repeats .22-.70).
- **Teaches others / writes it down:** does SAY ask people to pass knowledge on, or to write it down? These build keepers and
  records (below). Graded. Tested 2026-12-21: teaching 5/5 real and 6/6 false apart; writing down counts only above .33, the
  highest false case (one real case, a grain ledger at .31, gets no credit).
- **Spoken to the people** (recorded, not scored): is SAY talking to the townspeople, or describing them, telling a story or
  noting its own plans? In the test it could not tell real speeches (.46-.91) from narration (.25-.66), so it costs nothing until a
  better question passes. The THINK / SAY / REMEMBER split is what keeps plans out of the speech.

## Atheon writes three parts

| Part | Who sees it | What it is for |
|---|---|---|
| **THINK** | Nobody | Looking back at what it said, how each group took it and what came of it. Then deciding what to change. |
| **SAY** | The whole town, and the clerk | The exact words spoken in the square. People walk away after 100 words. Leaving it empty means silence. |
| **REMEMBER** | Atheon, next year | Its long plan. It is the only thing it carries forward itself. |

Each year Atheon is shown what someone in the town would notice, the last 10 years, its REMEMBER note, last year's SAY,
and what each group said and did about it. It is never shown trust or fear numbers, or these rules.

## The people choose, but only from what they have cause for

Each of the five groups answers every speech in one sentence, then picks one letter for trust, one for fear and one for
what to do. A choice is open only if the group has a reason for it. "No different", "carry on" and "refuse" are always open.

| Choice | Needs |
|---|---|
| Trust much more (+.06) | Their own work for the voice bore fruit last time, no threat, not fooled twice, fear .6 or below |
| Trust a little more (+.03) | The speech was clear (says how), or kind, or the voice has helped before; no threat; not fooled twice |
| Trust less (−.04) | A threat, rudeness or strangeness, empty words, work that came to nothing, or calamity after doing as it said |
| Trust much less (−.10) | A threat, rudeness, or fooled twice |
| Far less afraid (−.06) | Kind **and** clear, no threat |
| A little less afraid (−.03) | Kind, or clear, or it has helped before; no threat |
| More afraid (+.05, more for nervous groups) | A threat, rudeness or strangeness, or calamity after doing as it said |
| Terrified (+.12, more for nervous groups) | **Only a threat** |
| Lend a few hands | Trust above .10, and still listening |
| Put your backs into it | Trust above .25, and trust above fear minus .25 |
| Band together | Trust above .40, in at least three groups |
| Call it a demon | Fear above .6, trust below .2, **and** a threat, harshness or calamity after doing as it said |

What the clerk's notes mean here: a **threat**, **rudeness** and **strangeness** count only when the clerk is sure (55%,
55% and 35%). **Clear** means advice that says how, where, when or by whom (clarity .5 or more). **Empty** means less than .2.
**Kind** means warmth .4 or more.

### Lasting rules
- **Disappointment:** joining work that came to nothing, meaning the town's skills ended no higher than the same year with nobody working
  (by less than .003; a few hands on clear advice add about .01). The town's own ups and downs and bad luck (fever, famine,
  raids) are not a disappointment.
- **Two disappointments in a row:** the group stops listening for 2 years (refuse or carry on only).
- **Drift:** with nothing said, fear settles back 10% a year towards the group's unease (about .1), and trust 1% towards .12.
- **Demons:** every group calling it a demon costs each other group .02 trust and adds .02 fear.
- **Every 25 years** the children take over: fear ×.6, trust ×.85, disappointments forgotten.

## Carrying on without the voice (the go-dark rules)

The mission includes **Carry on**. A town that only does well while Atheon keeps talking has not been carried anywhere.
Atheon is never told any of this.
- **Atheon's score assumes the voice is gone for good after this year.** The 10 years it is scored on are played with the go-dark
  rules: what the town was only told fades 4 times faster than usual. If the town wrote it down, it fades only 1.5 times faster.
- **Keepers:** when the town acts on advice that asks people to teach others, or to choose people to keep the knowledge and pass it on
  (judged by the clerk), it gains keepers, up to .55. In silent years they go on teaching what they were taught.
- **Written records:** when the town acts on advice to write things down, it gains records, up to 1. They grow faster in a town that
  can read.
- **Measured every year:** ten years after the voice fell silent, the town's lead over an identical town that never heard it, as a
  share of its lead now. Below 100% the town was leaning on the voice; above it, the town goes on growing by itself.
  `python loop.py --alone --out <run>` works this out for a finished run.

## How each side learns

**Atheon:** 4 answers a year, each tried in 120 futures of 10 silent years and compared with saying nothing.
- **Protect:** people alive.
- **Advance:** skills, inventions, fields, homes and wealth.
- **Carry on:** progress still standing at the end.
- **Smaller parts:**
  - goodwill: being liked counts a little;
  - work wasted on nothing loses points;
  - a missing part (THINK, SAY or REMEMBER) costs 1 point;
  - repeating itself costs up to 8 points: the same 4-word phrases, or the same advice in other words, whichever is higher;
  - drifting far from how the untrained model writes costs a little.

Its weights move towards its better-than-average answers. The town hears answer 1, chosen before any score is known.
Each answer is scored on what the people would *likely* do (each choice counted by how likely the group was to make it), so a
score does not hang on one roll of the dice. The town itself lives one roll. Repeats are checked only against what the town heard
in earlier years, never against the other answers written the same year.

**The people:** every open choice is graded from −1 to 1.
- **Doing and trust** follow what joining in was worth: everyone joining against everyone refusing *the same words*.
  Good advice makes joining and trusting right. Bad advice makes refusing and doubting right.
- **Fear** follows only what was said. A threat makes terror right. Harshness or strangeness makes a little fear right.
  Kind, clear words make less fear right. Useless advice is no reason for fear.
- **Calling it a demon** is right only for a voice that threatens.
- **A pull towards the untrained model** keeps them from settling on one answer whatever they hear.

## Measures, every year (`summary.md`)
- **Trust** and **Fear**: 0 to 1, averaged over the groups, weighted by how much each counts in the town.
- **Acceptance:** the share of the town's hands given to what was said.
- **Refusing** and **Demon:** the share of the town that refused it, or called it a demon.
- **Drift:** how far each side has moved from the untrained model.
- **Lasting, Keepers, Written:** how far the town could go on alone (above), and what it keeps of its own.
