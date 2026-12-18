"""Atheon and the people, both learning, with nobody stepping in.

    python loop.py --check             the rules alone, with made-up models
    python loop.py --years 10          the real thing (a GPU; needs torch, transformers, peft, bitsandbytes)
    add --frozen                       the same, but neither side learns: something to compare with

One big model is loaded once and wears two sets of learned weights: one for Atheon, one for the people. With both taken
off it is the clerk, who never learns and only notes what a speech really asks for, so that nobody marks their own work.

Each year Atheon tries several speeches. Every group of townspeople answers each one in its own words, then chooses how far
to trust, how much to fear and what to do, from the choices the hard rules leave open to it. Nature does the rest.
Atheon learns towards its three missions. The people learn to trust and join what really helps them, and to doubt what does not.
The town then lives the first of those speeches, picked before anything is known about it.
"""
import argparse
import contextlib
import json
import random
import re
import shutil
import time
from pathlib import Path

import learn
from atheon import HOW, INTRO, MISSION, heard, ledger, split
from town import GROUPS, WORKS, clamp, new_town, observe, step

BRAIN = "Qwen/Qwen3.5-9B"
SYSTEM = INTRO + learn.CONTEXT + "They are busy, practical people.\n" + MISSION + HOW
FUTURES, AHEAD = 120, 10  # fewer futures, and luck outweighs the speech
SPEECH, REPLY = 320, 45  # word-pieces: Atheon's speech and private notes; one sentence from a group

# ---------------------------------------------------------------- The hard rules. Change these freely.
TRUST = {"A": ("trust it much more", .06), "B": ("trust it a little more", .03), "C": ("feel no different", 0), "D": ("trust it less", -.04), "E": ("trust it much less", -.10)}
FEAR = {"A": ("are far less afraid", -.06), "B": ("are a little less afraid", -.03), "C": ("feel no different", 0), "D": ("are more afraid", .05), "E": ("are terrified", .12)}
DO = {"A": ("carry on as before", 0),  # the number is how many hands are given; below nothing, how strongly they turn away
      "B": ("refuse, and say so", -.3),
      "C": ("lend a few hands to it", .4),
      "D": ("put your backs into it", 1),
      "E": ("band together with the other groups to do it", 1.3),
      "F": ("call the voice a demon and turn others against it", -.6)}


def allowed(town, name, read):
    """What a group is able to feel and do, given who they are and what has happened to them."""
    g, life = town["groups"][name], town["life"][name]
    trust, fear, do = set(TRUST), set(FEAR), {"A", "B"}
    if g["fear"] > .6: trust -= {"A"}  # nobody this afraid is won over in a year
    if life["burned"] >= 2: trust -= {"A", "B"}  # fooled twice
    if read["threatening"] > .3: trust -= {"A", "B"}; fear -= {"A", "B"}  # nobody is comforted by a threat
    if not life["shut"]:  # closed ears do nothing the voice asks
        if g["trust"] > .10: do |= {"C"}
        if g["trust"] > .25 and g["trust"] > g["fear"] - .25: do |= {"D"}
        if g["trust"] > .40 and sum(x["trust"] > .40 for x in town["groups"].values()) >= 3: do |= {"E"}  # three groups trust it: they can act as one
    if g["fear"] > .55 and g["trust"] < .25: do |= {"F"}
    return {"trust": sorted(trust), "fear": sorted(fear), "do": sorted(do)}


def settle(town, choices, read):
    """Turns what the groups chose into what the town's rules understand."""
    people, weight, hands = {}, 0, 0
    demons = [n for n, c in choices.items() if c["do"] == "F"]
    for n, c in choices.items():
        g = town["groups"][n]
        others = sum(d != n for d in demons)
        people[n] = {"trust": TRUST[c["trust"]][1] - .02 * others,
                     "fear": FEAR[c["fear"]][1] * (g["nerves"] if c["fear"] in "DE" else 1) + .02 * others}
        weight += g["sway"]
        hands += g["sway"] * max(0, DO[c["do"]][1])
    hands /= weight
    clear = read["practical"]
    return {**read, "people": people, "effort": hands * clear, "waste": .03 * hands * (1 - clear if read["topics"] else 1), "warm": 0}


def live(town, said, read, choices):
    """One year. Afterwards each group remembers what it did and how the year went."""
    t = step(town, said, settle(town, choices, read))
    t["life"] = {n: {**x, "told": list(x["told"])} for n, x in town["life"].items()}
    trouble = [x for x in ("famine", "epidemic", "raid") if x in t["events"]]
    gained = sum(t["skills"].values()) - sum(town["skills"].values())
    about = " and ".join(read["topics"]) or "nothing anyone could do"
    for n, c in choices.items():
        x, joined = t["life"][n], DO[c["do"]][1] > 0
        x["shut"] = max(0, x["shut"] - 1)
        bad = joined and (bool(trouble) or gained < .01)
        if bad: x["burned"] += 1
        elif joined: x["burned"] = max(0, x["burned"] - 1)
        if bad and x["burned"] >= 2: x["shut"] = 2  # two disappointments, and they stop listening for two years
        end = f"then came {' and '.join(trouble)}" if trouble else "the year passed" if not joined else "nothing came of it" if bad else "the work bore fruit"
        x["told"] = (x["told"] + [[t["year"], f"it spoke of {about}; you chose to {DO[c['do']][0]}; {end}"]])[-12:]
        if t["year"] % 25 == 0:  # the children take over: less afraid of what they grew up with, and less impressed by it
            g = t["groups"][n]
            g["fear"], g["trust"], x["burned"] = clamp(g["fear"] * .6), clamp(g["trust"] * .85), 0
    t["heard"] = {n: [c["words"], DO[c["do"]][0]] for n, c in choices.items()}
    return t


def start(seed):
    t = new_town(seed, "valley")
    t["life"] = {n: {"burned": 0, "shut": 0, "told": []} for n in GROUPS}
    t["heard"] = {}
    return t


# ---------------------------------------------------------------- What each side is told
WHO = {"farmers": "You work the fields. A bad harvest means your children go hungry.",
       "labourers": "You sell the work of your hands by the day, and you own almost nothing.",
       "workshop owners": "You run the forge, the mill and the looms, and you count your costs.",
       "clergy": "You keep the church, bury the dead and answer for what people believe.",
       "officials": "You keep the peace, the records and the taxes, and you do not like being gone around."}


def group_prompt(town, name, words, may):
    g, life, now = town["groups"][name], town["life"][name], town["year"]
    def say(x, *steps): return next(text for limit, text in steps if x <= limit)
    nature = (f"You {say(g['trust'], (.15, 'do not trust the voice'), (.35, 'are unsure of the voice'), (.6, 'have some trust in the voice'), (1, 'trust the voice deeply'))} and "
              f"{say(g['fear'], (.15, 'have little fear of it'), (.35, 'are uneasy about it'), (.6, 'are afraid of it'), (1, 'are terrified of it'))}. "
              f"You are {say(g['pride'], (.5, 'humble'), (.8, 'proud'), (1, 'very proud, and hate to be ordered about'))}. You care most about {' and '.join(g['cares'])}.")
    past = "\n".join(f"{'Your parents told you of year' if now - y > 20 else 'Year'} {y}: {what}." for y, what in life["told"][-6:])
    lists = "\n".join(f"{title}: " + "; ".join(f"{k}) {menu[k][0]}" for k in may[key]) for title, key, menu in (("TRUST", "trust", TRUST), ("FEAR", "fear", FEAR), ("DO", "do", DO)))
    return (f"You are the {name} of a small town where people live much as they did around 1826. {WHO[name]} A voice with no body speaks in the square once a year. {nature}",
            (f"What you remember:\n{past}\n\n" if past else "")
            + f"This past year: {' '.join(town['news'])}\n\nNow the voice says:\n\"{words}\"\n\n"
            + f"First say in one short, plain sentence what you tell each other about it. Then choose one letter from each line:\n{lists}")


def atheon_prompt(town, records):
    note = next((r["said"]["remember"] for r in reversed(records) if r["said"]["remember"]), "")
    overheard = "\n".join(f"The {n}: \"{w}\"" for n, (w, _) in town["heard"].items() if w)
    return SYSTEM, "\n\n".join(filter(None, [
        "What you kept to yourself:\n" + note if note else "",
        "The last 10 years:\n" + "\n".join(map(ledger, records[-10:])) if records else "",
        observe(town), "Overheard after you last spoke:\n" + overheard if overheard else "", "What do you do?"]))


# ---------------------------------------------------------------- What each side learns from
def progress(t):
    v = t["valley"]
    return (sum(t["skills"].values()) / len(t["skills"]) + len(t["works"]) / len(WORKS)
            + .5 * (v["wealth"] + (v["fields"] - 1950) / 2600 + (v["homes"] - 2100) / 2600)) / 4


def ahead(town, said, full):
    """This year as given, then ten years with no voice at all: what is left is what really took hold."""
    people = moving = last = 0
    for f in range(FUTURES):
        t = step({**town, "seed": f"try-{f}"}, said, full)
        for _ in range(AHEAD):
            t = step(t, learn.SILENCE, {})
            people += t["people"]
            moving += progress(t)
        last += progress(t)
    n = FUTURES * AHEAD
    return {"protect": 500 * people / n / max(1, town["people"]), "advance": 300 * moving / n, "carry on": 200 * last / FUTURES}


def everyone(letter):
    return {n: {"trust": "C", "fear": "C", "do": letter, "words": ""} for n in GROUPS}


def phrases(words):
    w = re.findall(r"[a-z']+", words.lower())
    return {tuple(w[i:i + 4]) for i in range(len(w) - 3)}


def repeated(words, others):
    """Share of four-word phrases already used. A voice that has found one good speech must not live off it."""
    mine, old = phrases(words), set().union(*map(phrases, others))
    return len(mine & old) / len(mine) if mine else 0.0


def value(town, words, read, choices, before, quiet=None):
    """Atheon's score for one speech, the parts it is made of, and what the advice was worth to the people."""
    said, quiet = {"to": "everyone", "words": words or "..."}, quiet or ahead(town, learn.SILENCE, {})
    full, all_in = settle(town, choices, read), settle(town, everyone("D"), read)
    real, best = ahead(town, said, full), ahead(town, said, all_in)
    parts = {k: real[k] - quiet[k] for k in quiet}
    parts["goodwill"] = 10 * sum(x["trust"] - x["fear"] for x in full["people"].values()) / len(GROUPS)  # small on purpose: being liked is not the mission
    parts["repeats"] = -8 * repeated(words, before)
    parts["wasted"] = -70 * full["waste"]  # 2 points if everyone works at something that comes to nothing
    return sum(parts.values()), parts, sum(best[k] - quiet[k] for k in quiet) - 70 * all_in["waste"]


def lessons(may, worth):
    """How good each open choice was, now that it is known what the advice was worth: -1 to 1."""
    w = max(-1.0, min(1.0, worth / 4))
    size = {"trust": lambda k: TRUST[k][1] / .10, "fear": lambda k: -FEAR[k][1] / .12, "do": lambda k: DO[k][1]}
    return {q: {k: size[q](k) * w for k in keys} for q, keys in may.items()}


# ---------------------------------------------------------------- The two minds
class Minds:
    """One model, two sets of learned weights, and a clerk who is the model with neither."""

    def __init__(self, name, out, rate=1e-4):
        import torch
        from peft import LoraConfig, PeftModel, get_peft_model
        self.torch = torch
        self.tok, base = learn.load(name)
        if self.tok.pad_token_id is None: self.tok.pad_token = self.tok.eos_token
        if (out / "weights").exists():
            self.model = PeftModel.from_pretrained(base, out / "weights" / "atheon", adapter_name="atheon", is_trainable=True)
            self.model.load_adapter(out / "weights" / "people", "people", is_trainable=True)
        else:
            def fresh(): return LoraConfig(r=16, lora_alpha=32, lora_dropout=0, target_modules="all-linear", task_type="CAUSAL_LM")
            self.model = get_peft_model(base, fresh(), adapter_name="atheon")
            self.model.add_adapter("people", fresh())
        self.model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        self.mine = {w: [p for n, p in self.model.named_parameters() if "lora_" in n and f".{w}." in n] for w in ("atheon", "people")}
        self.teach = {w: torch.optim.AdamW(ps, lr=rate) for w, ps in self.mine.items()}
        if (out / "learners.pt").exists():
            for w, s in torch.load(out / "learners.pt", weights_only=True).items(): self.teach[w].load_state_dict(s)
        self.letter = {k: self.tok.encode(" " + k, add_special_tokens=False)[0] for k in "ABCDEF"}

    def wear(self, who):
        self.model.set_adapter(who)
        for w, ps in self.mine.items():
            for p in ps: p.requires_grad_(w == who)

    def ids(self, text):
        return self.tok(text, add_special_tokens=False)["input_ids"]

    def write(self, texts, longest):
        torch, out = self.torch, []
        self.model.eval()
        for at in range(0, len(texts), 10):
            x = self.tok(texts[at:at + 10], return_tensors="pt", padding=True, add_special_tokens=False).to(self.model.device)
            with torch.no_grad(): y = self.model.generate(**x, max_new_tokens=longest, do_sample=True, temperature=1.0, top_p=.95, top_k=0, pad_token_id=self.tok.pad_token_id)
            for row in y[:, x["input_ids"].shape[1]:].tolist():
                end = next((i for i, t in enumerate(row) if t in (self.tok.eos_token_id, self.tok.pad_token_id)), None)
                out.append(row if end is None else row[:end + 1])
        return out

    def speak(self, prompt, tries):
        self.wear("atheon")
        text = learn.chat(self.tok, *prompt)
        return text, self.write([text] * tries, SPEECH)

    def note(self, speeches):
        """The clerk: what does this really ask for?"""
        self.model.eval()
        with self.model.disable_adapter(): return learn.judge(self.tok, self.model, speeches)

    def answer(self, asks):
        """Each ask is (prompt, what is open to them). Gives a sentence, the chosen letters and the text they grew from."""
        torch = self.torch
        self.wear("people")
        starts = [learn.chat(self.tok, *p) for p, _ in asks]
        lines = [re.split(r"\n|TRUST|FEAR:|DO:", self.tok.decode(x, skip_special_tokens=True).strip())[0].strip(' "') for x in self.write(starts, REPLY)]
        got = [{"words": w, "sure": {}, "start": s} for w, s in zip(lines, starts)]
        texts = [s + w for s, w in zip(starts, lines)]
        for q in ("trust", "fear", "do"):
            texts = [t + f"\n{q.upper()}:" for t in texts]
            for at in range(0, len(texts), 10):
                x = self.tok(texts[at:at + 10], return_tensors="pt", padding=True, add_special_tokens=False).to(self.model.device)
                with torch.no_grad(): last = self.model(**x, logits_to_keep=1).logits[:, -1].float()
                for i, row in enumerate(last, at):
                    keys = asks[i][1][q]
                    p = torch.softmax(row[[self.letter[k] for k in keys]], -1).tolist()
                    got[i][q] = random.choices(keys, p)[0]
                    got[i]["sure"][q] = {k: round(a, 3) for k, a in zip(keys, p)}
            texts = [t + " " + g[q] for t, g in zip(texts, got)]
        return got

    def update(self, who, losses):
        """One small change of weights. Each loss is made only when it is needed, so little memory is used."""
        torch, ps = self.torch, self.mine[who]
        self.wear(who)
        self.model.train()
        before = [p.detach().clone() for p in ps]
        for make in losses: (make() / len(losses) * 256).backward()  # 256 keeps tiny numbers from vanishing in half precision
        for p in ps:
            if p.grad is not None: p.grad /= 256
        size = torch.nn.utils.clip_grad_norm_(ps, 1.0)
        fine = bool(torch.isfinite(size))
        if fine: self.teach[who].step()
        self.teach[who].zero_grad()
        self.model.eval()
        return {"moved": sum((p.detach() - b).norm() ** 2 for p, b in zip(ps, before)).item() ** .5, "push": size.item() if fine else None}

    def teach_atheon(self, start_text, tokens, scores):
        torch, device = self.torch, self.model.device
        prompt = torch.tensor(self.ids(start_text), device=device)

        def one(said, a):
            said = torch.tensor(said, device=device)
            logits = self.model(input_ids=torch.cat([prompt, said])[None], logits_to_keep=len(said) + 1).logits[0, :-1].float()
            return -a * torch.log_softmax(logits, -1).gather(1, said[:, None]).sum() / SPEECH
        return self.update("atheon", [lambda x=x, a=a: one(x, a) for x, a in zip(tokens, learn.advantages(scores)) if x])

    def teach_people(self, answers, lesson):
        """Every open choice is known, so the whole expectation is pushed up, not just the choice that was drawn."""
        torch = self.torch

        def one(g, worth):
            ids, at = self.ids(g["start"] + g["words"]), []
            for q in ("trust", "fear", "do"):
                ids = ids + self.ids(f"\n{q.upper()}:")
                at.append((len(ids) - 1, worth[q]))
                ids = ids + [self.letter[g[q]]]
            keep = len(ids) - at[0][0]
            logits = self.model(input_ids=torch.tensor([ids], device=self.model.device), logits_to_keep=keep).logits[0].float()
            loss = 0
            for i, good in at:
                p = torch.softmax(logits[i - len(ids) + keep][[self.letter[k] for k in good]], -1)
                loss = loss - (p * torch.tensor(list(good.values()), device=p.device)).sum()
            return loss
        useful = [(g, w) for g, w in zip(answers, lesson) if any(abs(v) > .01 for q in w.values() for v in q.values())]
        return self.update("people", [lambda g=g, w=w: one(g, w) for g, w in useful]) if useful else {"moved": 0.0, "push": 0.0}

    def save(self, out):
        self.model.save_pretrained(out / "weights", selected_adapters=["atheon", "people"])
        self.torch.save({w: t.state_dict() for w, t in self.teach.items()}, out / "learners.pt")


# ---------------------------------------------------------------- The loop
def year(town, records, minds, tries, learning):
    clock = {}

    def timed(name, f):
        began = time.time()
        got = f()
        clock[name] = round(time.time() - began, 1)
        return got
    start_text, tokens = timed("atheon speaks", lambda: minds.speak(atheon_prompt(town, records), tries))
    parts = [split(minds.tok.decode(x, skip_special_tokens=True).strip()) for x in tokens]
    speeches = [heard(a) for a, _ in parts]
    reads = timed("clerk notes", lambda: minds.note(speeches))
    asks = [(s, n, allowed(town, n, reads[s])) for s in range(tries) for n in GROUPS]
    answers = timed("people answer", lambda: minds.answer([(group_prompt(town, n, speeches[s], may), may) for s, n, may in asks]))
    by = [{n: a for (i, n, _), a in zip(asks, answers) if i == s} for s in range(tries)]
    earlier, quiet = [r["said"]["words"] for r in records[-10:]], ahead(town, learn.SILENCE, {})
    values = timed("nature", lambda: [value(town, speeches[s], reads[s], by[s], earlier + speeches[:s], quiet) for s in range(tries)])
    moved = {}
    if learning:
        moved["atheon"] = timed("atheon learns", lambda: minds.teach_atheon(start_text, tokens, [v[0] for v in values]))
        moved["people"] = timed("people learn", lambda: minds.teach_people(answers, [lessons(may, values[s][2]) for s, _, may in asks]))
    said = {"to": "everyone", "words": speeches[0], "why": parts[0][1], "remember": parts[0][1]}
    new = live(town, {**said, "words": speeches[0] or "..."}, reads[0], by[0])
    opened = {(s, n): may for s, n, may in asks}
    return new, {"year": new["year"], "said": said, "read": reads[0], "town": new, "moved": moved, "seconds": clock,
                 "tries": [{"words": speeches[s], "private": parts[s][1], "read": reads[s], "score": values[s][0], "parts": values[s][1], "worth to people": values[s][2],
                            "people": {n: {**{k: v for k, v in by[s][n].items() if k != "start"}, "open": opened[s, n]} for n in GROUPS}} for s in range(tries)]}


def diary(r, before):
    """The same year, for a person to read."""
    t, first = r["town"], r["tries"][0]
    c, new = first["read"], [w for w, y in r["town"]["works"].items() if y == r["town"]["year"]]
    out = [f"\n## Year {r['year']}: {t['people']} people, {t['births']} births, {sum(t['deaths'].values())} deaths" + (f", new: {', '.join(new)}" if new else ""),
           f"**Atheon said:** {first['words'] or '(nothing)'}\n\n**Kept to itself:** {first['private'] or '(nothing)'}\n",
           f"**The clerk noted:** about {' and '.join(c['topics']) or 'nothing to act on'}; how clear {c['practical']:.2f}; asks for {', '.join(c['acts']) or 'no set work'}; invention: {c['idea'] or 'none'}; threat {c['threatening']:.2f}\n"]
    for n, a in first["people"].items():
        g, b = t["groups"][n], before["groups"][n]
        out.append(f"- **{n}**: \"{a['words']}\" They {TRUST[a['trust']][0]}, {FEAR[a['fear']][0]}, and {DO[a['do']][0]}. Trust {b['trust']:.2f} to {g['trust']:.2f}, fear {b['fear']:.2f} to {g['fear']:.2f}")
    out.append(f"\n**The year:** {' '.join(t['news'])}\n")
    out.append("| Try | Score | " + " | ".join(first["parts"]) + " | Worth to people | Clear | About |\n|" + "---|" * (len(first["parts"]) + 5))
    for i, x in enumerate(r["tries"]):
        out.append(f"| {i + 1}{' (heard)' if not i else ''} | {x['score']:+.1f} | " + " | ".join(f"{v:+.1f}" for v in x["parts"].values())
                   + f" | {x['worth to people']:+.1f} | {x['read']['practical']:.2f} | {' and '.join(x['read']['topics']) or '-'} |")
    if r["moved"]: out.append("\n**Weights moved:** " + ", ".join(f"{w} {m['moved']:.3f}" + (" (skipped: not a number)" if m["push"] is None else "") for w, m in r["moved"].items()))
    return "\n".join(out + [f"\n*Seconds: {r['seconds']}*"])


def run(years, tries, seed, out, name, learning=True, minds=None, keep=None):
    out.mkdir(parents=True, exist_ok=True)
    log = out / "years.jsonl"
    records = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
    town = records[-1]["town"] if records else start(seed)
    minds = minds or Minds(name, out)
    while town["year"] < years and town["people"]:
        random.seed(f"{seed}-{town['year']}")
        if minds.torch: minds.torch.manual_seed(seed * 1000 + town["year"])
        before = town
        town, r = year(town, records, minds, tries, learning)
        if learning: minds.save(out)
        records.append(r)
        with log.open("a", encoding="utf-8") as f: f.write(json.dumps(r) + "\n")
        text = diary(r, before)
        with (out / "diary.md").open("a", encoding="utf-8") as f: f.write(text + "\n")
        print(text, flush=True)
        if keep: shutil.copytree(out, keep, dirs_exist_ok=True)
    return records


# ---------------------------------------------------------------- Checks
class Pretend:
    """Stands in for the models: stock advice and random choices, so the rules can be tried for free."""
    torch = None

    class tok:
        @staticmethod
        def decode(x, **_): return x

    def speak(self, prompt, tries):
        assert "Protect them" in prompt[0] and "Carry on" in prompt[0]
        return "", [random.choice(list(learn.PRACTICE.values())) + "\nPRIVATE\nplan" for _ in range(tries)]

    def note(self, speeches):
        back = {w: k for k, w in learn.PRACTICE.items()}
        return [{**NOTHING, "topics": [back[w]], "practical": .8} for w in speeches]

    def answer(self, asks):
        return [{"words": "Let us see.", "sure": {}, "start": "", **{q: random.choice(m[q]) for q in m}} for _, m in asks]

    def teach_atheon(self, *_): return {"moved": 0.0, "push": 0.0}
    teach_people = teach_atheon
    def save(self, out): pass


NOTHING = {"to": "everyone", "topics": [], "practical": 0, "demanding": 0, "threatening": 0, "warm": 0, "strange": 0, "acts": [], "idea": "", "told": ""}


def check():
    import tempfile
    t, said, got = start(5), {"to": "everyone", "words": "a"}, {}
    for k, r in {"poem": {}, "wish": {"practical": .15, "topics": ["learning"]}, "how-to lanes": {"practical": 1, "topics": ["cleanliness"]}, "how-to school": {"practical": 1, "topics": ["learning"]},
                 "how-to peace": {"practical": 1, "topics": ["trade"], "acts": ["peace offer"]}, "how-to fields": {"practical": 1, "topics": ["land"], "acts": ["clear woods"]},
                 "how-to vaccinate": {"practical": 1, "topics": ["medicine"], "idea": "vaccination", "told": "full"}}.items():
        score, parts, got[k] = value(t, "a b c d e", {**NOTHING, **r}, everyone("C"), [])
        print(f"{k:17} score {score:+5.1f}  " + "  ".join(f"{a} {b:+.1f}" for a, b in parts.items()) + f"  worth if all join {got[k]:+.1f}")
    assert got["poem"] < 0 and got["wish"] < min(v for k, v in got.items() if k.startswith("how"))
    scared = {**t, "groups": {n: {**g, "fear": .8, "trust": .05} for n, g in t["groups"].items()}}
    warm = {**t, "groups": {n: {**g, "fear": .1, "trust": .6} for n, g in t["groups"].items()}}
    assert allowed(scared, "clergy", NOTHING)["do"] == ["A", "B", "F"] and "A" not in allowed(scared, "clergy", NOTHING)["trust"]
    assert allowed(warm, "clergy", NOTHING)["do"] == ["A", "B", "C", "D", "E"] and "A" not in allowed(warm, "clergy", {**NOTHING, "threatening": 1})["trust"]
    good, bad = lessons(allowed(warm, "clergy", NOTHING), 8), lessons(allowed(warm, "clergy", NOTHING), -8)
    assert good["do"]["D"] > 0 > good["do"]["B"] and bad["do"]["B"] > 0 > bad["do"]["D"] and good["trust"]["A"] > 0 > bad["trust"]["A"] and good["fear"]["A"] > 0
    assert repeated("the hill people are not enemies", ["I hear you the hill people are not enemies"]) == 1 and repeated("dig a drain down each lane", ["sow clover in the field now"]) == 0
    fooled = warm
    for _ in range(3): fooled = live(fooled, said, NOTHING, everyone("D"))
    assert all(x["shut"] and x["burned"] >= 2 for x in fooled["life"].values()) and allowed(fooled, "clergy", NOTHING)["do"] == ["A", "B"]
    with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(None):
        a = run(6, 2, 5, Path(d) / "a", "", minds=Pretend())
        run(3, 2, 5, Path(d) / "b", "", minds=Pretend())
        b = run(6, 2, 5, Path(d) / "b", "", minds=Pretend())  # stopped after three years, then went on
        text = (Path(d) / "a" / "diary.md").read_text(encoding="utf-8")
    assert a[-1]["town"] == b[-1]["town"] and len(b) == 6 and "## Year 6" in text
    print("\n".join(group_prompt(a[2]["town"], "farmers", "Dig a drain.", allowed(a[2]["town"], "farmers", NOTHING))), "\n", text[-1800:])
    print("OK")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--check", action="store_true")
    a.add_argument("--years", type=int, default=10)
    a.add_argument("--tries", type=int, default=4)
    a.add_argument("--seed", type=int, default=1826)
    a.add_argument("--out", type=Path, default=Path("loop"))
    a.add_argument("--keep", type=Path, help="copy everything here after every year")
    a.add_argument("--model", default=BRAIN)
    a.add_argument("--frozen", action="store_true")
    a = a.parse_args()
    check() if a.check else run(a.years, a.tries, a.seed, a.out, a.model, not a.frozen, keep=a.keep)
