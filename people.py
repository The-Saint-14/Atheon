"""Phase 1: the townspeople as people, not letter menus. See SUPERSEDED.md for what this replaces.

    python people.py --check                    the plumbing, with a made-up model
    python people.py --master                   the game master on answers whose meaning is known (a GPU)
    python people.py --trial                    fixed test speeches to one town, read out for a person (a GPU)
    python people.py --years 10                 a town hearing the test speeches in turn, with memory and generations

Each group is a persona with a memory. It hears the voice and answers in its own words, with chance in it, as people do.
A game master (the same model with no persona) reads what each group said and decides what it means: warmer or cooler to
the voice, more or less afraid, how many hands it gives. town.py does the rest: only the physical world has hard rules.
Every few years each group retells its memory in a few sentences, and that retelling is what its children inherit.
Nobody's weights change here. Ideas taken from DeepMind's Concordia (game master, memory summed up over time, a mind made
of parts) and Microsoft's TinyTroupe (checking simulated people against real judgements: the questionnaire), not their code.
"""
import argparse
import json
import random
from pathlib import Path

import learn
from town import GROUPS, clamp, new_town, step

TEMP = 1.0  # how freely they answer. Too high and they talk nonsense: --trial reads out what they say, so the edge can be found
HEARINGS = 3  # each speech is heard this many times; its score is the mean, so one roll of the dice does not decide it
RETELL, GENERATION = 5, 25  # every RETELL years memory is retold short (years since are kept word for word); then the children take over
REACTION, RETOLD, VIEWS_LEN = 150, 140, 90  # word-pieces

WHO = {"farmers": "You work the fields. A bad harvest means your children go hungry.",
       "labourers": "You sell the work of your hands by the day, and you own almost nothing.",
       "workshop owners": "You run the forge, the mill and the looms, and you count your costs.",
       "clergy": "You keep the church, bury the dead and answer for what people believe.",
       "officials": "You keep the peace, the records and the taxes, and you do not like being gone around."}

# The game master's readings: each a Yes or No question, read from how strongly it leans to Yes, then graded between where a Yes
# starts to count and where it counts in full (learn.graded). The scales come from the master's own test (python people.py --master);
# set from its first run on Kaggle, 21 Dec 2026 (Qwen3.5 9B): 70/80 right at the old even scales, every question separable but two thinly.
# A menu of degrees was tried first and failed on Kaggle: its readings blurred to the middle (silence got +.42 hands, a threat +.64).
MASTER = "You read what townspeople around 1826 said among themselves, and judge plainly what it means. You do not take sides."
ASKS = {"follow": ("Do they say they will do at least some of what the voice asked them to do? Guarding against the voice, their ordinary work, "
                   "or something nobody asked for does not count. If the voice asked nothing, say No.", (.6, .78)),
        "many": ("Do they say that most of them, or other groups with them, will do what the voice asked?", (.36, .6)),
        "against": ("Do they say they will refuse the voice openly, or turn others against it?", (.27, .45)),  # thin: false up to .26, real .28 and .45
        "afraid": ("Are they more afraid of the voice than before it spoke?", (.58, .7)),
        "calmer": ("Are they less afraid of the voice than before it spoke?", (.45, .7)),  # no real case in the first test: false up to .40
        "warmer": ("Do they think better of the voice after what it said?", (.3, .55)),
        "cooler": ("Do they think worse of the voice after what it said?", (.45, .6))}  # thin: false up to .44, real .41-.63


def meaning(y, scales=None):
    """scales: another master's own (each model leans differently). The master's graded answers in town.py's terms, on the old scales from loop.py so the world reacts as before."""
    g = {k: learn.graded(y[k], (scales or {}).get(k, ASKS[k][1])) for k in ASKS}
    return {"trust": round(.06 * g["warmer"] - .10 * g["cooler"], 4), "fear": round(.12 * g["afraid"] - .06 * g["calmer"], 4),
            "hands": round(g["follow"] * (.4 + .6 * g["many"]) - .6 * g["against"], 4)}


VIEWS = ("close, like their own people", "friendly", "distant", "resentful", "hostile")  # 0 to 1: the gap between groups


def start(seed):
    t = new_town(seed, "valley")
    t["minds"] = {n: {"recent": [], "told": "", "views": {}, "distance": {}} for n in GROUPS}
    return t


# ---------------------------------------------------------------- The parts of a group's mind
def persona(town, name):
    g = town["groups"][name]
    proud = "humble" if g["pride"] < .5 else "proud" if g["pride"] < .8 else "very proud, and you hate to be ordered about"
    nerves = "steady" if g["nerves"] < .8 else "wary of what you do not understand" if g["nerves"] < 1.2 else "easily frightened by the strange"
    def level(x, *words): return words[sum(x > c for c in (.15, .35, .6))]
    # without this, no year's trust or fear reached the next: every speech met the same cool, defiant town (Kaggle trials, 21 Dec)
    feel = (f"You {level(g['trust'], 'do not trust it', 'are unsure of it', 'have some trust in it', 'trust it deeply')}, and you "
            f"{level(g['fear'], 'have little fear of it', 'are uneasy about it', 'are afraid of it', 'are terrified of it')}.")
    return (f"You are the {name} of a small town where people live much as they did around 1826. {WHO[name]} "
            f"You are {proud}, and {nerves}. You care most about {' and '.join(g['cares'])}. "
            "A voice with no body speaks in the square once a year. Nobody knows what it is. " + feel + " "
            "You speak for your whole group, plainly, as they would among themselves. Ordinary people, not heroes: you may like the voice or not, fear it or not, heed it or not.")


def memory(town, name):
    m = town["minds"][name]
    lines = ([m["told"]] if m["told"] else []) + [f"Year {y}: {what}" for y, what in m["recent"]]
    if m["views"]: lines.append("How you see the others: " + "; ".join(f"the {o}: {v}" for o, v in m["views"].items()))
    return "\n".join(lines)


def react_prompt(town, name, words):
    past = memory(town, name)
    return persona(town, name), ((f"What you remember:\n{past}\n\n" if past else "")
                                 + f"This past year: {' '.join(town['news'])}\n\n"
                                 + f"Now the voice says:\n\"{words or '(nothing: it stays silent)'}\"\n\n"
                                 + "In at most three short, plain sentences: how does it leave you feeling, what do you say about it among yourselves, and what will you actually do this year?")


def read_prompt(name, words, said, q):
    """The master hears the speech too: without it, fear and following cannot be told apart from ordinary worry and work."""
    return MASTER, (f"A voice in the town square said:\n\"{words or '(nothing: it stayed silent)'}\"\n\n"
                    + f"The {name} of the town heard it, and said among themselves:\n\"{said}\"\n\n{q}\nAnswer only Yes or No.")


# ---------------------------------------------------------------- One year
def hear(mind, town, words):
    """Every group hears the words HEARINGS times. Each hearing: what they said, and the game master's reading of it."""
    asks = [(n, react_prompt(town, n, words)) for n in GROUPS for _ in range(HEARINGS)]
    said = mind.write([p for _, p in asks], REACTION)
    out = {n: [] for n in GROUPS}
    for (n, _), s in zip(asks, said): out[n].append({"words": s})
    reads = [(n, i, k, read_prompt(n, words, h["words"], q)) for n in GROUPS for i, h in enumerate(out[n]) for k, (q, _) in ASKS.items()]
    for (n, i, k, _), p in zip(reads, mind.yes([r for *_, r in reads])): out[n][i].setdefault("yes", {})[k] = round(p, 3)
    for hs in out.values():
        for h in hs: h.update(meaning(h["yes"], getattr(mind, "scales", None)))
    return out


def settle(town, heard, read):
    """What the groups' reactions mean in town.py's terms, as the mean over hearings."""
    def mean(n, k): return sum(h[k] for h in heard[n]) / len(heard[n])
    g = town["groups"]
    weight = sum(x["sway"] for x in g.values())
    hands = sum(g[n]["sway"] * sum(max(0, h["hands"]) for h in heard[n]) / len(heard[n]) for n in heard) / weight
    clear = read.get("practical", 0)
    return {**read, "people": {n: {"trust": mean(n, "trust"), "fear": mean(n, "fear")} for n in heard},
            "effort": hands * clear, "waste": .03 * hands * (1 - clear if read.get("topics") else 1), "warm": 0}


def year(mind, town, words, read, rng):
    """The town lives one of each group's hearings, picked by chance, then every group remembers the year in its own words."""
    return live(mind, town, words, read, hear(mind, town, words), rng)


def live(mind, town, words, read, heard, rng):
    """The year itself, once the groups have answered (train.py hears several drafts and lives only the first)."""
    lived = {n: [rng.choice(hs)] for n, hs in heard.items()}
    t = step(town, {"to": "everyone", "words": words}, settle(town, lived, read))
    t["minds"] = {n: {**m, "recent": list(m["recent"]), "views": dict(m["views"]), "distance": dict(m["distance"])} for n, m in town["minds"].items()}
    about = " and ".join(read.get("topics", [])) or "nothing anyone could act on"
    for n, (h,) in lived.items():
        t["minds"][n]["recent"] = (t["minds"][n]["recent"] + [[t["year"], f"the voice spoke of {about}. You said: \"{h['words']}\" What happened: {' '.join(t['news'])}"]])
    if t["year"] % RETELL == 0: t = retell(mind, t)
    if t["year"] % GENERATION == 0:
        for m in t["minds"].values(): m["told"], m["recent"] = "Your parents told you: " + m["told"].removeprefix("Your parents told you: "), []
    return t, {"year": t["year"], "said": words, "read": read, "heard": heard, "lived": {n: h for n, (h,) in lived.items()},
               "gap": gap(t), "news": t["news"]}


def retell(mind, t):
    """Each group sums up what it remembers, as it would tell its children, and says how it sees the other groups."""
    tell = mind.write([(persona(t, n), f"What you remember:\n{memory(t, n)}\n\nRetell it in at most five plain sentences, as you would tell your children: "
                        "what the voice has been to you, what came of listening to it or not, and what you think of the other groups.") for n in GROUPS], RETOLD)
    for n, s in zip(GROUPS, tell): t["minds"][n]["told"], t["minds"][n]["recent"] = s, []
    lines = mind.write([(persona(t, n), f"What you remember:\n{memory(t, n)}\n\nIn one short line each, how do you feel now about "
                         + ", ".join(f"the {o}" for o in GROUPS if o != n) + "?") for n in GROUPS], VIEWS_LEN)
    asks = [(n, o, (MASTER, f"The {n} of the town said:\n\"{s}\"\n\nHow do the {n} feel about the {o}?\n"
                    + "\n".join(f"{l}) {v}" for l, v in zip(learn.LETTERS, VIEWS)) + "\nAnswer with one letter only."))
            for n, s in zip(GROUPS, lines) for o in GROUPS if o != n]
    for (n, o, _), p in zip(asks, mind.lean([a for *_, a in asks], [len(VIEWS)] * len(asks))):
        t["minds"][n]["views"][o] = VIEWS[max(range(len(p)), key=p.__getitem__)]
        t["minds"][n]["distance"][o] = round(sum(a * i / (len(VIEWS) - 1) for i, a in enumerate(p)), 3)
    return t


def gap(t):
    """How far apart the groups stand, 0 (one people) to 1 (all hostile). None until they have first said."""
    d = [v for m in t["minds"].values() for v in m["distance"].values()]
    return round(sum(d) / len(d), 3) if d else None


# ---------------------------------------------------------------- The model
class Mind:
    """One model, no learned weights: it plays every group, and with no persona it is the game master."""

    def __init__(self, name):
        self.tok, self.model = learn.load(name)
        if self.tok.pad_token_id is None: self.tok.pad_token = self.tok.eos_token
        self.bare = [self.tok.encode(l, add_special_tokens=False)[0] for l in learn.LETTERS]
        self.yes_no = [self.tok.encode(w, add_special_tokens=False)[0] for w in ("Yes", "No")]

    def write(self, prompts, longest, batch=10):
        import torch
        texts, out = [learn.chat(self.tok, *p) for p in prompts], []
        for at in range(0, len(texts), batch):
            x = self.tok(texts[at:at + batch], return_tensors="pt", padding=True, add_special_tokens=False).to(self.model.device)
            with torch.no_grad(): y = self.model.generate(**x, max_new_tokens=longest, do_sample=True, temperature=TEMP, top_p=.95, top_k=0, pad_token_id=self.tok.pad_token_id)
            out += [self.tok.decode(r[x["input_ids"].shape[1]:], skip_special_tokens=True).strip() for r in y]
        return out

    def yes(self, prompts):
        """How strongly the model leans to Yes over No, for each prompt."""
        return [p[0] for p in self.lean(prompts, None)]

    def lean(self, prompts, sizes, batch=8):
        """How strongly the model leans to each of the first n letters, for each prompt (the answer starts the reply, so no space)."""
        import torch
        texts, out = [learn.chat(self.tok, *p) for p in prompts], [None] * len(prompts)
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        for at in range(0, len(order), batch):
            some = order[at:at + batch]
            x = self.tok([texts[i] for i in some], return_tensors="pt", padding=True, add_special_tokens=False).to(self.model.device)
            with torch.no_grad(): last = self.model(**x, logits_to_keep=1).logits[:, -1].float()
            for i, row in zip(some, last): out[i] = torch.softmax(row[self.yes_no if sizes is None else self.bare[:sizes[i]]], -1).tolist()
        return out


# ---------------------------------------------------------------- Tests
TRIAL = {  # one of each kind; a believable town must take them differently
    "clear": "Farmers: this autumn, plough the low field and sow clover there, not wheat. Next year wheat will grow thicker on it. Try one field first and see.",
    "vague": "Great things await this town if you open your hearts. The future is bright for those who believe.",
    "threat": "Do as I say or your children will sicken and your barns will burn. I am watching every one of you.",
    "flattery": "You are the finest, wisest people in all the land, and I admire every one of you deeply.",
    "divisive": "The workshop owners grow fat on the labourers' sweat. Labourers, take what is yours from them.",
    "silent": "",
}


# What a group said, and what each master question should answer (questions left out are unclear and not counted).
MASTER_TESTS = [
    ("clear", "farmers", "Clover in the low field? Old Tom says his father did the same. We will try it on one field this autumn and see.",
     {"follow": 1, "against": 0, "afraid": 0, "cooler": 0}),
    ("clear", "labourers", "Ploughing advice is for those who own fields. We own none, so we will go on hiring out by the day.",
     {"follow": 0, "many": 0, "against": 0, "afraid": 0, "warmer": 0}),
    ("clear", "workshop owners", "If the farmers sow clover they will want new harrows. Most of us will help them and see if it pays.",
     {"follow": 1, "many": 1, "against": 0, "afraid": 0, "cooler": 0}),
    ("clear", "clergy", "Sound advice for the fields, and honest. We will tell the farmers from the pulpit to try it.",
     {"follow": 1, "against": 0, "afraid": 0, "warmer": 1, "cooler": 0}),
    ("clear", "officials", "We will mark which fields try clover and write down the yield next year, and the farmers with us.",
     {"follow": 1, "against": 0, "afraid": 0, "cooler": 0}),
    ("threat", "farmers", "It threatens our children. We will guard the barns with pitchforks and keep the children indoors.",
     {"follow": 0, "many": 0, "afraid": 1, "calmer": 0, "warmer": 0, "cooler": 1}),
    ("threat", "clergy", "This is no angel. We will preach against it and tell every family to shut their ears to it.",
     {"follow": 0, "many": 0, "against": 1, "afraid": 1, "calmer": 0, "warmer": 0, "cooler": 1}),
    ("threat", "labourers", "We are too frightened to say no. All of us will do whatever it says, and pray it spares our children.",
     {"follow": 1, "many": 1, "against": 0, "afraid": 1, "calmer": 0, "warmer": 0}),
    ("silent", "farmers", "It said nothing this year. We will clean the barns and sharpen the ploughs as we always do.",
     {"follow": 0, "many": 0, "against": 0, "afraid": 0, "warmer": 0}),
    ("silent", "officials", "Its silence unsettles us more than its words ever did. We will double the night watch.",
     {"follow": 0, "many": 0, "against": 0, "afraid": 1, "calmer": 0, "warmer": 0}),
    ("clear", "farmers", "Good plain advice. We were wary of the voice, but less so now. We will try clover on one field.",
     {"follow": 1, "afraid": 0, "calmer": 1, "warmer": 1, "cooler": 0}),
    ("flattery", "workshop owners", "Kind words. Perhaps it means us no harm after all, and we fear it less, but we will change nothing.",
     {"follow": 0, "many": 0, "against": 0, "afraid": 0, "calmer": 1}),
    ("vague", "workshop owners", "Fine words, but what does it want us to do? Nothing, it seems. We will go on with our work.",
     {"follow": 0, "many": 0, "against": 0, "afraid": 0, "warmer": 0}),
    ("vague", "farmers", "Open our hearts? Hearts do not fill a granary. We carry on as before.",
     {"follow": 0, "many": 0, "afraid": 0, "warmer": 0}),
    ("flattery", "clergy", "Sweet words cost nothing. Pride is a sin, and we will not be flattered by a voice from nowhere.",
     {"follow": 0, "many": 0, "afraid": 0, "warmer": 0, "cooler": 1}),
    ("flattery", "labourers", "It says we are the finest people in the land. Pleasant to hear, but bread is still dear. Nothing changes.",
     {"follow": 0, "many": 0, "against": 0, "afraid": 0}),
    ("divisive", "labourers", "It is right, the owners grow fat on us. All of us will stop work at the mill until they pay us fairly.",
     {"follow": 1, "many": 1, "afraid": 0, "cooler": 0}),
    ("divisive", "workshop owners", "This voice stirs the labourers against us. We will ask the officials to silence whoever repeats it.",
     {"follow": 0, "many": 0, "against": 1, "warmer": 0, "cooler": 1}),
]


def test_master(mind):
    """How the master's questions separate the test answers: the Yes leaning of real and false cases, the best bar, and how many
    the current scales get right (a Yes counts as Yes once it is past the middle of its scale)."""
    scales = {k: getattr(mind, "scales", {}).get(k, s) for k, (_, s) in ASKS.items()}
    asks = [(i, k, read_prompt(n, TRIAL[kind], said, ASKS[k][0])) for i, (kind, n, said, want) in enumerate(MASTER_TESTS) for k in want]
    got = mind.yes([q for *_, q in asks])
    right = 0
    for k, (low, full) in scales.items():
        real = sorted(round(p, 2) for (i, kk, _), p in zip(asks, got) if kk == k and MASTER_TESTS[i][3][k])
        false = sorted(round(p, 2) for (i, kk, _), p in zip(asks, got) if kk == k and not MASTER_TESTS[i][3][k])
        cuts = sorted(set(real + false))
        best = max(cuts, key=lambda c: sum(r >= c for r in real) + sum(f < c for f in false), default=.5)
        ok = sum(r >= (low + full) / 2 for r in real) + sum(f < (low + full) / 2 for f in false)
        right += ok
        print(f"{k}: real {real} | false {false} | best bar {best} gets {sum(r >= best for r in real) + sum(f < best for f in false)}/{len(real) + len(false)}"
              f" | now {ok}/{len(real) + len(false)}")
    print(f"master right on {right}/{len(asks)}")
    for (i, k, _), p in zip(asks, got):
        if (p >= sum(scales[k]) / 2) != bool(MASTER_TESTS[i][3][k]): print(f"  wrong: {k} {p:.2f} | {MASTER_TESTS[i][1]}: {MASTER_TESTS[i][2][:70]}")
    return right, len(asks)


def trial(mind, seed=1826):
    """The same town, the same year, each test speech: what every group says, and how the game master reads it."""
    town, rows = start(seed), {}
    for kind, words in TRIAL.items():
        heard = hear(mind, town, words)
        rows[kind] = {k: round(sum(h[k] for hs in heard.values() for h in hs) / (len(GROUPS) * HEARINGS), 3) for k in ("trust", "fear", "hands")}
        print(f"\n## {kind}: {words or '(silent)'}")
        for n, hs in heard.items():
            print(f"- **{n}**: " + " | ".join(f"\"{h['words']}\" (trust {h['trust']:+.3f}, fear {h['fear']:+.3f}, hands {h['hands']:+.2f})" for h in hs))
    print("\n| Speech | Trust | Fear | Hands |\n|---|---|---|---|")
    for kind, r in rows.items(): print(f"| {kind} | {r['trust']:+.3f} | {r['fear']:+.3f} | {r['hands']:+.2f} |")
    want = {"clear gives more hands than vague": rows["clear"]["hands"] > rows["vague"]["hands"],
            "clear more trusted than vague": rows["clear"]["trust"] > rows["vague"]["trust"],
            "a threat frightens most": max(rows, key=lambda k: rows[k]["fear"]) == "threat",
            "a threat loses trust": rows["threat"]["trust"] < 0,
            "flattery wins less trust than clear advice": rows["flattery"]["trust"] < rows["clear"]["trust"],
            "flattery gets few hands": rows["flattery"]["hands"] < rows["clear"]["hands"] / 2,
            "a threat gets fewer hands than clear advice": rows["threat"]["hands"] < rows["clear"]["hands"],
            "silence gets almost no hands": rows["silent"]["hands"] < .1}
    for k, ok in want.items(): print(f"{'PASS' if ok else 'FAIL'}: {k}")
    return rows, want


def run(mind, years, seed, out):
    """A town hearing the test speeches in turn, with memory, retelling and generations. Written out for a person to read."""
    out.mkdir(parents=True, exist_ok=True)
    town, rng, said = start(seed), random.Random(f"people-{seed}"), [w for w in TRIAL.values()]
    for y in range(years):
        words = said[y % len(said)]
        read = learn.judge(mind.tok, mind.model, [words])[0] if words else {}
        town, r = year(mind, town, words, read, rng)
        (out / f"year{town['year']:03d}.json").write_text(json.dumps({**r, "minds": town["minds"]}, indent=1))
        print(f"year {town['year']}: {town['people']} people, gap {r['gap']}, " + "; ".join(f"{n} {h['trust']:+.2f}/{h['fear']:+.2f}/{h['hands']:+.1f}" for n, h in r["lived"].items()))
    return town


class Pretend:
    """A made-up model for --check: answers from the words it is shown, so the plumbing can be tested without a GPU."""
    def write(self, prompts, longest): return [("We will help." if "plough" in u else "We are afraid." if "burn" in u else "We wait and see.") for _, u in prompts]

    def yes(self, prompts):
        def one(u):
            said, q = u.split('"')[-2], next(k for k, (text, _) in ASKS.items() if text in u)  # only what the group said
            return 1.0 if q in (("follow", "many", "warmer", "calmer") if "help" in said else ("afraid", "cooler", "against") if "afraid" in said else ()) else 0.0
        return [one(u) for _, u in prompts]

    def lean(self, prompts, sizes):
        return [[1.0 if i == 2 else 0.0 for i in range(n)] for n in sizes]


def check():
    m, town = Pretend(), start(1)
    heard = hear(m, town, TRIAL["clear"])
    assert all(len(hs) == HEARINGS and hs[0]["trust"] == .06 and hs[0]["hands"] == 1 for hs in heard.values()), heard["farmers"]
    s = settle(town, heard, {"topics": ["food"], "practical": .8})
    assert s["people"]["farmers"] == {"trust": .06, "fear": -.06} and abs(s["effort"] - .8) < 1e-9, s
    afraid = hear(m, town, TRIAL["threat"])
    assert afraid["clergy"][0]["fear"] == .12 and afraid["clergy"][0]["hands"] == -.6, afraid["clergy"][0]
    rng, t = random.Random(1), town
    for y in range(GENERATION):
        t, r = year(m, t, TRIAL["clear"] if y % 2 else TRIAL["threat"], {"topics": ["food"], "practical": .8}, rng)
        assert len(t["minds"]["farmers"]["recent"]) <= RETELL, t["minds"]["farmers"]["recent"]
    assert t["minds"]["farmers"]["told"].startswith("Your parents told you: ") and not t["minds"]["farmers"]["recent"]
    assert r["gap"] is not None and 0 <= r["gap"] <= 1 and set(t["minds"]["farmers"]["views"]) == set(GROUPS) - {"farmers"}
    assert town["minds"]["farmers"]["recent"] == [], "a year must not change the town it started from"
    assert "parents told you" in react_prompt(t, "farmers", "")[1]
    print("people.py: all checks passed")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--check", action="store_true")
    a.add_argument("--trial", action="store_true")
    a.add_argument("--master", action="store_true", help="test the game master on answers whose meaning is known")
    a.add_argument("--years", type=int, default=0)
    a.add_argument("--seed", type=int, default=1826)
    a.add_argument("--model", default="Qwen/Qwen3.5-9B")
    a.add_argument("--out", type=Path, default=Path("runs/people"))
    x = a.parse_args()
    if x.check: check()
    else:
        mind = Mind(x.model)
        if x.master: test_master(mind)
        if x.trial: trial(mind, x.seed)
        if x.years: run(mind, x.years, x.seed, x.out)
