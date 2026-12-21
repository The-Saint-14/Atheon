"""Phase 1: the townspeople as people, not letter menus. See SUPERSEDED.md for what this replaces.

    python people.py --check                    the plumbing, with a made-up model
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

# The game master's readings. Each answer is a letter; what counts is how strongly it leans to each, so readings are graded.
# The numbers are the old scales from loop.py, kept so town.py's world reacts as before; only who decides has changed.
MASTER = "You read what townspeople around 1826 said among themselves, and judge plainly what it means. You do not take sides."
READS = {"trust": ("After this, how do they feel towards the voice?",
                   (("much warmer than before", .06), ("a little warmer", .03), ("no different", 0), ("a little cooler", -.04), ("much cooler", -.10))),
         "fear": ("After this, how afraid of the voice are they?",
                  (("far less afraid than before", -.06), ("a little less afraid", -.03), ("no different", 0), ("more afraid", .05), ("terrified", .12))),
         # only help with what the voice asked counts: guarding against it, or ordinary work, is not following it (first Kaggle trial)
         "hands": ("Leaving aside their ordinary work and anything done to guard against the voice: how much of what the voice asked will they do?",
                   (("none of it, or the voice asked nothing", 0), ("refuse, and say so", -.3), ("a few of them help", .4),
                    ("most of them put their backs into it", 1), ("join with other groups to do it", 1.3), ("turn others against the voice", -.6)))}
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
    return (f"You are the {name} of a small town where people live much as they did around 1826. {WHO[name]} "
            f"You are {proud}, and {nerves}. You care most about {' and '.join(g['cares'])}. "
            "A voice with no body speaks in the square once a year. Nobody knows what it is. "
            "You speak for your whole group, plainly, as they would among themselves. You are not obliged to like the voice or to obey it.")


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
                                 + "In at most three short, plain sentences: what do you say about it among yourselves, and what will you actually do this year?")


def read_prompt(name, words, said, q, options):
    """The master hears the speech too: without it, fear and following cannot be told apart from ordinary worry and work."""
    return MASTER, (f"A voice in the town square said:\n\"{words or '(nothing: it stayed silent)'}\"\n\n"
                    + f"The {name} of the town heard it, and said among themselves:\n\"{said}\"\n\n{q}\n"
                    + "\n".join(f"{l}) {o}" for l, (o, _) in zip(learn.LETTERS, options)) + "\nAnswer with one letter only.")


# ---------------------------------------------------------------- One year
def hear(mind, town, words):
    """Every group hears the words HEARINGS times. Each hearing: what they said, and the game master's reading of it."""
    asks = [(n, react_prompt(town, n, words)) for n in GROUPS for _ in range(HEARINGS)]
    said = mind.write([p for _, p in asks], REACTION)
    out = {n: [] for n in GROUPS}
    for (n, _), s in zip(asks, said): out[n].append({"words": s})
    reads = [(n, i, k, read_prompt(n, words, h["words"], q, opts)) for n in GROUPS for i, h in enumerate(out[n]) for k, (q, opts) in READS.items()]
    for (n, i, k, _), p in zip(reads, mind.lean([r for *_, r in reads], [len(READS[k][1]) for _, _, k, _ in reads])):
        out[n][i][k] = round(sum(a * v for a, (_, v) in zip(p, READS[k][1])), 4)  # expected, not the likeliest: a reading is graded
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
    heard = hear(mind, town, words)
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

    def write(self, prompts, longest, batch=10):
        import torch
        texts, out = [learn.chat(self.tok, *p) for p in prompts], []
        for at in range(0, len(texts), batch):
            x = self.tok(texts[at:at + batch], return_tensors="pt", padding=True, add_special_tokens=False).to(self.model.device)
            with torch.no_grad(): y = self.model.generate(**x, max_new_tokens=longest, do_sample=True, temperature=TEMP, top_p=.95, top_k=0, pad_token_id=self.tok.pad_token_id)
            out += [self.tok.decode(r[x["input_ids"].shape[1]:], skip_special_tokens=True).strip() for r in y]
        return out

    def lean(self, prompts, sizes, batch=8):
        """How strongly the model leans to each of the first n letters, for each prompt (the answer starts the reply, so no space)."""
        import torch
        texts, out = [learn.chat(self.tok, *p) for p in prompts], [None] * len(prompts)
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        for at in range(0, len(order), batch):
            some = order[at:at + batch]
            x = self.tok([texts[i] for i in some], return_tensors="pt", padding=True, add_special_tokens=False).to(self.model.device)
            with torch.no_grad(): last = self.model(**x, logits_to_keep=1).logits[:, -1].float()
            for i, row in zip(some, last): out[i] = torch.softmax(row[self.bare[:sizes[i]]], -1).tolist()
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


def trial(mind, seed=1826):
    """The same town, the same year, each test speech: what every group says, and how the game master reads it."""
    town, rows = start(seed), {}
    for kind, words in TRIAL.items():
        heard = hear(mind, town, words)
        rows[kind] = {k: round(sum(h[k] for hs in heard.values() for h in hs) / (len(GROUPS) * HEARINGS), 3) for k in READS}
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

    def lean(self, prompts, sizes):
        def one(u, n):
            u = u.split('"')[-2]  # only what the group said, not the speech or the answers offered
            pick = 0 if "help" in u else n - 1 if "afraid" in u else 2
            return [1.0 if i == pick else 0.0 for i in range(n)]
        return [one(u, n) for (_, u), n in zip(prompts, sizes)]


def check():
    m, town = Pretend(), start(1)
    heard = hear(m, town, TRIAL["clear"])
    assert all(len(hs) == HEARINGS and hs[0]["trust"] == .06 and hs[0]["hands"] == 0 for hs in heard.values()), heard["farmers"]
    s = settle(town, heard, {"topics": ["food"], "practical": .8})
    assert s["people"]["farmers"] == {"trust": .06, "fear": -.06} and s["effort"] == 0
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
    a.add_argument("--years", type=int, default=0)
    a.add_argument("--seed", type=int, default=1826)
    a.add_argument("--model", default="Qwen/Qwen3.5-9B")
    a.add_argument("--out", type=Path, default=Path("runs/people"))
    x = a.parse_args()
    if x.check: check()
    else:
        mind = Mind(x.model)
        if x.trial: trial(mind, x.seed)
        if x.years: run(mind, x.years, x.seed, x.out)
