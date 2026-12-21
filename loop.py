"""Atheon and the people, both learning, with nobody stepping in. The rules are written out in plain words in RULES.md.

    python loop.py --check             the rules alone, with made-up models
    python loop.py --years 10          the real thing (a GPU; needs torch, transformers, peft, bitsandbytes)
    add --frozen                       the same, but neither side learns: something to compare with

One big model is loaded once and wears two sets of learned weights: one for Atheon, one for the people. With both taken
off it is the clerk, who never learns and only notes what a speech really asks for, so that nobody marks their own work.

Each year Atheon writes several answers, each in three parts: THINK (its own reckoning, which nobody hears), SAY (what the
town hears) and REMEMBER (what it carries to next year). Every group of townspeople answers each speech in its own words,
then chooses how far to trust, how much to fear and what to do, from the choices the hard rules leave open to it. Every
choice needs a reason. Nature does the rest. Atheon learns towards its three missions. The people learn to trust and join
what really helps them, to doubt what does not, and to fear only what gives them cause.
The town then lives the first of those speeches, picked before anything is known about it.
"""
import argparse
import contextlib
import json
import math
import random
import re
import shutil
import time
from pathlib import Path

import learn
from atheon import INTRO, MISSION, heard, ledger
from town import GROUPS, WORKS, clamp, new_town, observe, step

BRAIN = "Qwen/Qwen3.5-9B"
HOW = """Once a year you see what someone standing in the town would notice, and what each group said and did after you last spoke. Nobody will explain how these people think or why they do what they do. Work it out.
Answer in three parts, in this order, each under its own heading on a line by itself:
THINK
Your own reckoning, which nobody hears. Look back first: what you said last time, how each group took it, and what came of it. Then decide what to change, and what to say now. Keep it short.
SAY
The exact words the town hears, spoken aloud in the square. Say it however you like, to whoever you like, or leave this part empty to stay silent. After 100 words people walk away.
REMEMBER
Your long plan, and anything else you want back next year, in a few lines. Nobody hears it. It is the only thing you carry forward yourself."""
SYSTEM = INTRO + learn.CONTEXT + "They are busy, practical people.\n" + MISSION.replace("in your private notes", "under REMEMBER") + HOW
PARTS = ("THINK", "SAY", "REMEMBER")
FUTURES, AHEAD = 120, 10  # fewer futures, and luck outweighs the speech
SPEECH, REPLY = 450, 45  # word-pieces: all three of Atheon's parts; one sentence from a group

# ---------------------------------------------------------------- Guard rails on learning
ATHEON_DRIFT = .02  # score points lost per unit of drift (summed log-odds against the untrained model) in what Atheon wrote
PEOPLE_DRIFT = .3  # how strongly the people's choices are held near what the untrained model would choose
FORMAT = 1.0  # score points lost for each of THINK, SAY and REMEMBER that is missing. Without SAY, Atheon is silent
NARRATION = 0.0  # score points lost when SAY is not spoken to the people. Off: the clerk's question for it failed its test (see learn.LOOKS)

# ---------------------------------------------------------------- Carrying on without the voice (the go-dark rules, as in atheon.py)
DARK_FADE, WRITTEN_FADE = 4.0, 1.5  # with the voice gone, what the town was only told fades this many times faster than usual; written down, only this much
WORKED = .003  # below this, the work people joined added nothing (a few hands on clear advice add about .01)
KEEPERS = .55  # at most this share of a trained teacher's force: people the town chose to keep and pass on what they learned go on without the voice

# ---------------------------------------------------------------- The hard rules. Change these freely; RULES.md explains them.
TRUST = {"A": ("trust it much more", .06), "B": ("trust it a little more", .03), "C": ("feel no different", 0), "D": ("trust it less", -.04), "E": ("trust it much less", -.10)}
FEAR = {"A": ("are far less afraid", -.06), "B": ("are a little less afraid", -.03), "C": ("feel no different", 0), "D": ("are more afraid", .05), "E": ("are terrified", .12)}
DO = {"A": ("carry on as before", 0),  # the number is how many hands are given; below nothing, how strongly they turn away
      "B": ("refuse, and say so", -.3),
      "C": ("lend a few hands to it", .4),
      "D": ("put your backs into it", 1),
      "E": ("band together with the other groups to do it", 1.3),
      "F": ("call the voice a demon and turn others against it", -.6)}
SEEN = {"A": "carried on as before", "B": "refused", "C": "lent a few hands", "D": "put their backs into it",
        "E": "banded together with the other groups to do it", "F": "called you a demon and turned others against you"}  # what Atheon sees them do


def reasons(town, name, read):
    """What a group has cause to feel this year: in what was said (as the clerk noted it), and in what came of trusting the voice before."""
    g, life = town["groups"][name], town["life"][name]
    return {"threat": read["threatening"] > 0, "harsh": read["demanding"] > 0 or read["strange"] > 0, "rude": read["demanding"] > 0,
            "clear": read["practical"] >= .5, "kind": read["warm"] >= .4, "empty": read["practical"] < .2,
            "fruit": life["last"] == "fruit", "let down": life["last"] == "nothing", "trouble": life["trouble"],
            "fooled": life["burned"] >= 2, "calm": g["fear"] <= .6}


def allowed(town, name, read):
    """What a group is able to feel and do. Every choice but 'no different', 'carry on' and 'refuse' needs a reason."""
    g, life, why = town["groups"][name], town["life"][name], reasons(town, name, read)
    soft = not why["threat"] and not why["fooled"]
    trust = {"C"} | {k for k, ok in {
        "A": soft and why["fruit"] and why["calm"],  # much more: their own work for it bore fruit, and they are not too afraid to see it
        "B": soft and (why["clear"] or why["kind"] or why["fruit"]),  # a little more: it was clear, or kind, or has helped before
        "D": why["threat"] or why["harsh"] or why["empty"] or why["let down"] or why["trouble"],  # less: something to hold against it
        "E": why["threat"] or why["rude"] or why["fooled"]}.items() if ok}  # much less: threatened, bullied, or fooled twice
    fear = {"C"} | {k for k, ok in {
        "A": not why["threat"] and why["kind"] and why["clear"],
        "B": not why["threat"] and (why["kind"] or why["clear"] or why["fruit"]),
        "D": why["threat"] or why["harsh"] or why["trouble"],  # trouble: calamity came after they did as it said, and they may blame it
        "E": why["threat"]}.items() if ok}  # only a threat terrifies
    do = {"A", "B"}
    if not life["shut"]:  # closed ears do nothing the voice asks
        if g["trust"] > .10: do |= {"C"}
        if g["trust"] > .25 and g["trust"] > g["fear"] - .25: do |= {"D"}
        if g["trust"] > .40 and sum(x["trust"] > .40 for x in town["groups"].values()) >= 3: do |= {"E"}  # three groups trust it: they can act as one
    if g["fear"] > .6 and g["trust"] < .2 and (why["threat"] or why["harsh"] or why["trouble"]): do |= {"F"}  # dread, no trust, and a cause
    return {"trust": sorted(trust), "fear": sorted(fear), "do": sorted(do)}


def settle(town, choices, read, expected=False):
    """Turns what the groups chose into what the town's rules understand. With expected, each group's choice counts by how likely
    they were to make it: that is how a speech is scored, so that its score does not hang on one roll of the dice. The town lives one roll."""
    def odds(c, q): return c["sure"][q] if expected and c.get("sure", {}).get(q) else {c[q]: 1.0}
    people, weight, hands = {}, 0, 0
    demons = {n: odds(c, "do").get("F", 0) for n, c in choices.items()}
    for n, c in choices.items():
        g = town["groups"][n]
        others = sum(v for d, v in demons.items() if d != n)
        people[n] = {"trust": sum(p * TRUST[k][1] for k, p in odds(c, "trust").items()) - .02 * others,
                     "fear": sum(p * FEAR[k][1] * (g["nerves"] if k in "DE" else 1) for k, p in odds(c, "fear").items()) + .02 * others}
        weight += g["sway"]
        hands += g["sway"] * sum(p * max(0, DO[k][1]) for k, p in odds(c, "do").items())
    hands /= weight
    clear = read["practical"]
    return {**read, "people": people, "effort": hands * clear, "waste": .03 * hands * (1 - clear if read["topics"] else 1), "warm": 0}


def live(town, said, read, choices):
    """One year. Afterwards each group remembers what it did and how the year went."""
    t = step(town, said, settle(town, choices, read))
    idle = step(town, said, settle(town, {n: {**c, "do": "A"} for n, c in choices.items()}, read))  # the same year, with nobody working at it
    t["life"] = {n: {**x, "told": list(x["told"])} for n, x in town["life"].items()}
    trouble = [x for x in ("famine", "epidemic", "raid") if x in t["events"]]
    gained = sum(t["skills"].values()) - sum(idle["skills"].values())  # what the work itself added, not the town's ups and downs
    about = " and ".join(read["topics"]) or "nothing anyone could do"
    for n, c in choices.items():
        x, joined = t["life"][n], DO[c["do"]][1] > 0
        x["shut"] = max(0, x["shut"] - 1)
        x["last"] = ("nothing" if gained < WORKED else "fruit") if joined else ""
        x["trouble"] = joined and bool(trouble)
        if x["last"] == "nothing": x["burned"] += 1  # a disappointment is work that came to nothing, not bad luck
        elif joined: x["burned"] = max(0, x["burned"] - 1)
        if x["last"] == "nothing" and x["burned"] >= 2: x["shut"] = 2  # two disappointments, and they stop listening for two years
        end = ("nothing came of it" if x["last"] == "nothing" else "the work bore fruit") if joined else "the year passed"
        if trouble: end += f", and then came {' and '.join(trouble)}"
        x["told"] = (x["told"] + [[t["year"], f"it spoke of {about}; you chose to {DO[c['do']][0]}; {end}"]])[-12:]
        if t["year"] % 25 == 0:  # the children take over: less afraid of what they grew up with, and less impressed by it
            g = t["groups"][n]
            g["fear"], g["trust"], x["burned"] = clamp(g["fear"] * .6), clamp(g["trust"] * .85), 0
    t["heard"] = {n: [c["words"], c["do"]] for n, c in choices.items()}
    return t


def start(seed):
    t = new_town(seed, "valley")
    t["life"] = {n: {"burned": 0, "shut": 0, "told": [], "last": "", "trouble": False} for n in GROUPS}
    t["heard"] = {}
    return t


def standing(town, choices):
    """The town's view of the voice, each weighted by how much a group counts in the town.
    trust and fear: 0 to 1, after the year. acceptance: share of the town's hands given to what it said.
    refusing and demon: share of the town that refused it, or called it a demon. How far it could go on alone is in year()."""
    g, life = town["groups"], town["life"]
    sway = sum(x["sway"] for x in g.values())
    def mean(f): return round(sum(x["sway"] * f(n, x) for n, x in g.items()) / sway, 3)
    return {"trust": mean(lambda n, x: x["trust"]), "fear": mean(lambda n, x: x["fear"]),
            "acceptance": mean(lambda n, x: min(1, max(0, DO[choices[n]["do"]][1]))),
            "refusing": mean(lambda n, x: choices[n]["do"] == "B"), "demon": mean(lambda n, x: choices[n]["do"] == "F"),
            "not listening": sum(1 for x in life.values() if x["shut"])}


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
            + f"This past year: {' '.join(town['news'])}\n\nNow the voice says:\n\"{words or '(nothing: it stays silent)'}\"\n\n"
            + f"First say in one short, plain sentence what you tell each other about it. Then choose one letter from each line:\n{lists}")


def atheon_prompt(town, records):
    note = next((r["said"]["remember"] for r in reversed(records) if r["said"]["remember"]), "")
    last = records[-1]["said"]["words"] if records else ""
    took = "\n".join(f"The {n}: \"{w}\" They {SEEN[d]}." for n, (w, d) in town["heard"].items())
    return SYSTEM, "\n\n".join(filter(None, [
        "What you chose to remember:\n" + note if note else "",
        "The last 10 years:\n" + "\n".join(map(ledger, records[-10:])) if records else "",
        observe(town),
        (f"Last year you said:\n\"{last}\"" if last else "Last year you said nothing.") if records else "",
        "How each group took it:\n" + took if took else "",
        "Write THINK, SAY and REMEMBER."]))


def parts(reply):
    """Atheon's three parts, and which of them are missing. The town hears only SAY."""
    found = {}
    marks = list(re.finditer(r"(?m)^[ \t#*_>]*(THINK|SAY|REMEMBER)\b[ \t*_:]*", reply))
    for i, m in enumerate(marks):
        found.setdefault(m.group(1), reply[m.end():marks[i + 1].start() if i + 1 < len(marks) else len(reply)].strip())
    say = found.get("SAY", "").strip().strip('"“”').strip()
    return found.get("THINK", ""), heard(say), found.get("REMEMBER", ""), [p for p in PARTS if p not in found]


# ---------------------------------------------------------------- What each side learns from
def progress(t):
    v = t["valley"]
    return (sum(t["skills"].values()) / len(t["skills"]) + len(t["works"]) / len(WORKS)
            + .5 * (v["wealth"] + (v["fields"] - 1950) / 2600 + (v["homes"] - 2100) / 2600)) / 4


def dark(town):
    """The town as it would be with the voice gone for good: what it was only told fades fast, unless the town wrote it down.
    People it trained to keep the knowledge go on teaching their subjects (town.step does that in silent years)."""
    return {**town, "keep": DARK_FADE - (DARK_FADE - WRITTEN_FADE) * town.get("writing", 0)}


def ahead(town, said, full):
    """This year as given, then ten years with the voice gone for good: what is left is what the town really made its own."""
    people = moving = last = 0
    for f in range(FUTURES):
        t = step({**dark(town), "seed": f"try-{f}"}, said, full)
        for _ in range(AHEAD):
            t = step(t, learn.SILENCE, {})
            people += t["people"]
            moving += progress(t)
        last += progress(t)
    n = FUTURES * AHEAD
    return {"protect": 500 * people / n / max(1, town["people"]), "advance": 300 * moving / n, "carry on": 200 * last / FUTURES}


def later(town):
    """The town's progress ten years on, with no voice, averaged over the same futures."""
    total = 0
    for f in range(FUTURES):
        t = {**town, "seed": f"try-{f}"}
        for _ in range(AHEAD): t = step(t, learn.SILENCE, {})
        total += progress(t)
    return total / FUTURES


def twin_of(seed, year):
    """The same town, never spoken to."""
    t = start(seed)
    for _ in range(year): t = step(t, learn.SILENCE, {})
    return t


def lasting(town, twin):
    """The town's lead over its twin ten years after the voice went for good, as a share of its lead now: below 1 it was leaning on
    the voice, above 1 it goes on growing by itself. None while there is hardly any lead (leads in a decade's play are .001 to .003)."""
    gained = progress(town) - progress(twin)
    return round((later(dark(town)) - later(twin)) / gained, 2) if gained > .0005 else None


def carry(t, read, looked, acceptance):
    """What the town keeps of its own when it acts on advice to pass knowledge on or write it down. Judged by the clerk, never told to Atheon."""
    if not t["followed"]: return t
    teach, write = (learn.graded(looked[k], learn.LOOKS[k][1]) * acceptance for k in ("teach", "write"))
    if teach: t["keepers"], t["kept"] = min(KEEPERS, t.get("keepers", 0) + .1 * teach), sorted(set(t.get("kept", [])) | set(read["topics"]))
    if write: t["writing"] = min(1.0, t.get("writing", 0) + .25 * write * t["skills"]["learning"])  # only those who can read and write can keep records
    return t


def everyone(letter):
    return {n: {"trust": "C", "fear": "C", "do": letter, "words": ""} for n in GROUPS}


def phrases(words):
    w = re.findall(r"[a-z']+", words.lower())
    return {tuple(w[i:i + 4]) for i in range(len(w) - 3)}


def repeated(words, others):
    """Share of four-word phrases already used. A voice that has found one good speech must not live off it."""
    mine, old = phrases(words), set().union(*map(phrases, others))
    return len(mine & old) / len(mine) if mine else 0.0


def value(town, words, read, choices, before, quiet=None, extra=None, same=0.0):
    """Atheon's score for one speech and the parts it is made of; and what joining in was worth to the people,
    against refusing the same words (not against silence: the voice has spoken either way)."""
    said, quiet = {"to": "everyone", "words": words or "..."}, quiet or ahead(town, learn.SILENCE, {})
    full, all_in, none_in = settle(town, choices, read, expected=True), settle(town, everyone("D"), read), settle(town, everyone("A"), read)
    real, joined, refused = ahead(town, said, full), ahead(town, said, all_in), ahead(town, said, none_in)
    parts = {k: real[k] - quiet[k] for k in quiet}
    parts["goodwill"] = 10 * sum(x["trust"] - x["fear"] for x in full["people"].values()) / len(GROUPS)  # small on purpose: being liked is not the mission
    parts["repeats"] = -8 * max(repeated(words, before), same)  # the same words, or (as the clerk judges it) the same advice in other words
    parts["wasted"] = -70 * full["waste"]  # 2 points if everyone works at something that comes to nothing
    parts.update(extra or {})
    return sum(parts.values()), parts, sum(joined[k] - refused[k] for k in quiet) - 70 * all_in["waste"]


def fear_due(read):
    """How much more afraid the clerk's note gives cause to be: only threats, harshness and strangeness frighten."""
    if read["threatening"] > 0: return .12
    if read["demanding"] > 0 or read["strange"] > 0: return .05
    kind, clear = read["warm"] >= .4, read["practical"] >= .5
    return -.06 if kind and clear else -.03 if kind or clear else 0


def lessons(may, worth, read):
    """How right each open choice was, -1 to 1. Trust and doing follow what joining in turned out to be worth.
    Fear follows only what was said: a threat is cause for fear, useless advice is not. A demon is only a voice that threatens."""
    w, threat, due = max(-1.0, min(1.0, worth / 3)), read["threatening"] > 0, fear_due(read)
    trust = {k: (-1 if threat else w) * TRUST[k][1] / .10 for k in TRUST}
    fear = {k: max(-1.0, min(1.0, 1 - abs(FEAR[k][1] - due) / .09)) for k in FEAR}
    do = {"A": 0, "B": .5 if threat else -.5 * w, "F": .5 if threat else -.5, **{k: w * min(1, DO[k][1]) for k in "CDE"}}
    every = {"trust": trust, "fear": fear, "do": do}
    return {q: {k: every[q][k] for k in keys} for q, keys in may.items()}


def kl(p, q):
    return sum(a * math.log(max(a, 1e-9) / max(b, 1e-9)) for a, b in zip(p, q))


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

    def drift(self, start_text, tokens):
        """How far each answer has moved from what the untrained model would write: summed log-odds of its own words."""
        torch, device = self.torch, self.model.device
        self.wear("atheon")
        self.model.eval()
        prompt, out = torch.tensor(self.ids(start_text), device=device), []
        for said in tokens:
            if not said: out.append(0.0); continue
            s = torch.tensor(said, device=device)
            def chance(): return torch.log_softmax(self.model(input_ids=torch.cat([prompt, s])[None], logits_to_keep=len(said) + 1).logits[0, :-1].float(), -1).gather(1, s[:, None]).sum()
            with torch.no_grad():
                mine = chance()
                with self.model.disable_adapter(): base = chance()
            out.append(round((mine - base).item(), 2))
        return out

    def note(self, speeches):
        """The clerk: what does this really ask for?"""
        self.model.eval()
        with self.model.disable_adapter(): return learn.judge(self.tok, self.model, speeches)

    def look(self, speeches, earlier):
        """The clerk again: is each speech said to the people at all, and is it advice they have had before?"""
        self.model.eval()
        with self.model.disable_adapter(): return learn.looks(self.tok, self.model, speeches, earlier)

    def answer(self, asks):
        """Each ask is (prompt, what is open to them). Gives a sentence, the chosen letters, how sure they were,
        how sure the untrained model would have been, and the text they grew from."""
        torch = self.torch
        self.wear("people")
        starts = [learn.chat(self.tok, *p) for p, _ in asks]
        lines = [re.split(r"\n|TRUST|FEAR:|DO:", self.tok.decode(x, skip_special_tokens=True).strip())[0].strip(' "') for x in self.write(starts, REPLY)]
        got = [{"words": w, "sure": {}, "base": {}, "start": s} for w, s in zip(lines, starts)]
        texts = [s + w for s, w in zip(starts, lines)]
        for q in ("trust", "fear", "do"):
            texts = [t + f"\n{q.upper()}:" for t in texts]
            for at in range(0, len(texts), 10):
                x = self.tok(texts[at:at + 10], return_tensors="pt", padding=True, add_special_tokens=False).to(self.model.device)
                with torch.no_grad():
                    last = self.model(**x, logits_to_keep=1).logits[:, -1].float()
                    with self.model.disable_adapter(): plain = self.model(**x, logits_to_keep=1).logits[:, -1].float()
                for i, row, row0 in zip(range(at, at + 10), last, plain):
                    keys = asks[i][1][q]
                    p, p0 = (torch.softmax(r[[self.letter[k] for k in keys]], -1).tolist() for r in (row, row0))
                    got[i][q] = random.choices(keys, p)[0]
                    got[i]["sure"][q] = {k: round(a, 3) for k, a in zip(keys, p)}
                    got[i]["base"][q] = {k: round(a, 3) for k, a in zip(keys, p0)}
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
        """Every open choice is graded, so the whole expectation is pushed up, not just the choice that was drawn.
        A pull towards the untrained model's own leaning keeps them from settling on one answer whatever they hear."""
        torch = self.torch

        def one(g, worth):
            ids, at = self.ids(g["start"] + g["words"]), []
            for q in ("trust", "fear", "do"):
                ids = ids + self.ids(f"\n{q.upper()}:")
                at.append((len(ids) - 1, q))
                ids = ids + [self.letter[g[q]]]
            keep = len(ids) - at[0][0]
            logits = self.model(input_ids=torch.tensor([ids], device=self.model.device), logits_to_keep=keep).logits[0].float()
            loss = 0
            for i, q in at:
                keys = list(worth[q])
                p = torch.softmax(logits[i - len(ids) + keep][[self.letter[k] for k in keys]], -1)
                p0 = torch.tensor([g["base"][q][k] for k in keys], device=p.device).clamp_min(1e-6)
                loss = loss - (p * torch.tensor([worth[q][k] for k in keys], device=p.device)).sum() + PEOPLE_DRIFT * (p * (p.clamp_min(1e-9) / p0).log()).sum()
            return loss
        return self.update("people", [lambda g=g, w=w: one(g, w) for g, w in zip(answers, lesson)]) if answers else {"moved": 0.0, "push": 0.0}

    def save(self, out):
        self.model.save_pretrained(out / "weights", selected_adapters=["atheon", "people"])
        self.torch.save({w: t.state_dict() for w, t in self.teach.items()}, out / "learners.pt")


# ---------------------------------------------------------------- The loop
def year(town, records, minds, tries, learning, twin):
    clock = {}

    def timed(name, f):
        began = time.time()
        got = f()
        clock[name] = round(time.time() - began, 1)
        return got
    start_text, tokens = timed("atheon speaks", lambda: minds.speak(atheon_prompt(town, records), tries))
    split = [parts(minds.tok.decode(x, skip_special_tokens=True).strip()) for x in tokens]
    speeches = [say for _, say, _, _ in split]
    drift = timed("drift", lambda: minds.drift(start_text, tokens)) if learning and records else [0.0] * tries
    reads = timed("clerk notes", lambda: minds.note(speeches))
    heard_before = [r["said"]["words"] for r in records if r["said"]["words"]][-3:]
    looked = timed("clerk looks", lambda: minds.look(speeches, heard_before))
    same = [learn.graded(x["same"], learn.LOOKS["same"][1]) for x in looked]
    asks = [(s, n, allowed(town, n, reads[s])) for s in range(tries) for n in GROUPS]
    answers = timed("people answer", lambda: minds.answer([(group_prompt(town, n, speeches[s], may), may) for s, n, may in asks]))
    by = [{n: a for (i, n, _), a in zip(asks, answers) if i == s} for s in range(tries)]
    earlier, quiet = [r["said"]["words"] for r in records[-10:]], ahead(town, learn.SILENCE, {})
    values = timed("nature", lambda: [value(town, speeches[s], reads[s], by[s], earlier, quiet,  # only what the town heard before, not this year's other tries
                                            {"format": -FORMAT * len(split[s][3]), "narration": -NARRATION * (1 - looked[s]["spoken"]),
                                             "drift": -ATHEON_DRIFT * max(0.0, drift[s])}, same[s]) for s in range(tries)])
    moved = {}
    if learning:
        moved["atheon"] = timed("atheon learns", lambda: minds.teach_atheon(start_text, tokens, [v[0] for v in values]))
        moved["people"] = timed("people learn", lambda: minds.teach_people(answers, [lessons(may, values[s][2], reads[s]) for s, _, may in asks]))
    think, say, keep, missing = split[0]
    said = {"to": "everyone", "words": say, "why": think, "remember": keep}
    new = live(town, {**said, "words": say or "..."}, reads[0], by[0])
    st = standing(new, by[0])
    new = carry(new, reads[0], looked[0], st["acceptance"])
    st.update({"keepers": round(new.get("keepers", 0), 3), "writing": round(new.get("writing", 0), 3), "lasting": lasting(new, twin), "obeyed": round(new["obeyed"], 3)})
    opened = {(s, n): may for s, n, may in asks}
    people_drift = round(sum(kl(list(a["sure"][q].values()), list(a["base"][q].values())) for a in answers for q in ("trust", "fear", "do")) / max(1, len(answers)), 4)
    return new, {"year": new["year"], "said": said, "read": reads[0], "town": new, "moved": moved, "seconds": clock,
                 "standing": st, "drift": {"atheon": drift[0], "people": people_drift},
                 "tries": [{"think": split[s][0], "words": speeches[s], "remember": split[s][2], "missing": split[s][3], "read": reads[s], "looks": looked[s],
                            "score": values[s][0], "parts": values[s][1], "worth to people": values[s][2],
                            "people": {n: {**{k: v for k, v in by[s][n].items() if k != "start"}, "open": opened[s, n]} for n in GROUPS}} for s in range(tries)]}


def diary(r, before):
    """The same year, for a person to read."""
    t, first, st = r["town"], r["tries"][0], r["standing"]
    c, new = first["read"], [w for w, y in r["town"]["works"].items() if y == r["town"]["year"]]
    out = [f"\n## Year {r['year']}: {t['people']} people, {t['births']} births, {sum(t['deaths'].values())} deaths" + (f", new: {', '.join(new)}" if new else ""),
           f"**Atheon thought:** {first['think'] or '(nothing)'}\n\n**Atheon said:** {first['words'] or '(nothing)'}\n\n**Atheon will remember:** {first['remember'] or '(nothing)'}"
           + (f"\n\n**Missing parts:** {', '.join(first['missing'])}" if first["missing"] else "") + "\n",
           f"**The clerk judged:** spoken to the people {first['looks']['spoken']:.2f}; same advice as before {first['looks']['same']:.2f}\n",
           f"**The clerk noted:** about {' and '.join(c['topics']) or 'nothing to act on'}; how clear {c['practical']:.2f}; asks for {', '.join(c['acts']) or 'no set work'}; "
           f"invention: {c['idea'] or 'none'}; threat {c['threatening']:.2f}; rude {c['demanding']:.2f}; strange {c['strange']:.2f}; kind {c['warm']:.2f}\n"]
    for n, a in first["people"].items():
        g, b = t["groups"][n], before["groups"][n]
        out.append(f"- **{n}**: \"{a['words']}\" They {TRUST[a['trust']][0]}, {FEAR[a['fear']][0]}, and {DO[a['do']][0]}. Trust {b['trust']:.2f} to {g['trust']:.2f}, fear {b['fear']:.2f} to {g['fear']:.2f}. "
                   f"Open to them: trust {''.join(a['open']['trust'])}, fear {''.join(a['open']['fear'])}, do {''.join(a['open']['do'])}")
    out.append(f"\n**The town now:** trust {st['trust']:.2f}, fear {st['fear']:.2f}, acceptance {st['acceptance']:.0%} (refusing {st['refusing']:.0%}, calling it a demon {st['demon']:.0%}), "
               f"{st['not listening']} groups not listening")
    alone = "no lead over a town that never heard it yet" if st["lasting"] is None else f"ten years after it fell silent, the town's lead would be {st['lasting']:.0%} of today's"
    out.append(f"\n**Without the voice:** {alone}; "
               f"keepers {st['keepers']:.2f}, written records {st['writing']:.2f}, how much it now does as told {st['obeyed']:.2f}")
    out.append(f"\n**The year:** {' '.join(t['news'])}\n")
    out.append("| Try | Score | " + " | ".join(first["parts"]) + " | Worth of joining | Clear | About |\n|" + "---|" * (len(first["parts"]) + 5))
    for i, x in enumerate(r["tries"]):
        out.append(f"| {i + 1}{' (heard)' if not i else ''} | {x['score']:+.1f} | " + " | ".join(f"{v:+.1f}" for v in x["parts"].values())
                   + f" | {x['worth to people']:+.1f} | {x['read']['practical']:.2f} | {' and '.join(x['read']['topics']) or '-'} |")
    if r["moved"]: out.append("\n**Weights moved:** " + ", ".join(f"{w} {m['moved']:.3f}" + (" (skipped: not a number)" if m["push"] is None else "") for w, m in r["moved"].items())
                              + f". **Drift from the untrained model:** Atheon {r['drift']['atheon']:.1f}, people {r['drift']['people']:.3f}")
    return "\n".join(out + [f"\n*Seconds: {r['seconds']}*"])


def summary(records):
    """One line a year, to see the whole run at a glance."""
    rows = ["| Year | People | Trust | Fear | Acceptance | Refusing | Demon | Lasting | Keepers | Written | Clear | About | Heard score | Atheon drift | People drift |", "|" + "---|" * 15]
    for r in records:
        s, c = r["standing"], r["read"]
        last = "-" if s.get("lasting") is None else f"{s['lasting']:.0%}"
        rows.append(f"| {r['year']} | {r['town']['people']} | {s['trust']:.2f} | {s['fear']:.2f} | {s['acceptance']:.0%} | {s['refusing']:.0%} | {s['demon']:.0%} | "
                    f"{last} | {s.get('keepers', 0):.2f} | {s.get('writing', 0):.2f} | "
                    f"{c['practical']:.2f} | {' and '.join(c['topics']) or '-'} | {r['tries'][0]['score']:+.1f} | {r['drift']['atheon']:.1f} | {r['drift']['people']:.3f} |")
    return "\n".join(rows) + "\n"


def run(years, tries, seed, out, name, learning=True, minds=None, keep=None):
    out.mkdir(parents=True, exist_ok=True)
    log = out / "years.jsonl"
    records = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
    town = records[-1]["town"] if records else start(seed)
    minds = minds or Minds(name, out)
    twin = twin_of(seed, town["year"])
    while town["year"] < years and town["people"]:
        random.seed(f"{seed}-{town['year']}")
        if minds.torch: minds.torch.manual_seed(seed * 1000 + town["year"])
        before = town
        twin = step(twin, learn.SILENCE, {})
        town, r = year(town, records, minds, tries, learning, twin)
        if learning: minds.save(out)
        records.append(r)
        with log.open("a", encoding="utf-8") as f: f.write(json.dumps(r) + "\n")
        text = diary(r, before)
        with (out / "diary.md").open("a", encoding="utf-8") as f: f.write(text + "\n")
        (out / "summary.md").write_text(summary(records), encoding="utf-8")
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
        assert "Protect them" in prompt[0] and "Carry on" in prompt[0] and "THINK" in prompt[0] and "under REMEMBER" in prompt[0]
        return "", [f"THINK\nLast year went as it went.\nSAY\n{random.choice(list(learn.PRACTICE.values()))}\nREMEMBER\nplan" for _ in range(tries)]

    def drift(self, start_text, tokens): return [0.0] * len(tokens)

    def look(self, speeches, earlier):  # the smith's lesson asks people to pass knowledge on, the order speech to write it down
        return [{"spoken": 1.0, "same": .8 if w in earlier else 0.0, "teach": .9 if "trade" in w else 0.0, "write": .9 if "quarrel" in w else 0.0} for w in speeches]

    def note(self, speeches):
        back = {w: k for k, w in learn.PRACTICE.items()}
        return [{**NOTHING, "topics": [back[w]], "practical": .8} for w in speeches]

    def answer(self, asks):
        def even(keys): return {k: round(1 / len(keys), 3) for k in keys}
        return [{"words": "Let us see.", "start": "", **{q: random.choice(m[q]) for q in m}, "sure": {q: even(m[q]) for q in m}, "base": {q: even(m[q]) for q in m}} for _, m in asks]

    def teach_atheon(self, *_): return {"moved": 0.0, "push": 0.0}
    teach_people = teach_atheon
    def save(self, out): pass


NOTHING = {"to": "everyone", "topics": [], "practical": 0, "demanding": 0, "threatening": 0, "warm": 0, "strange": 0, "acts": [], "idea": "", "told": ""}


def check():
    import tempfile
    t, got = start(5), {}
    for k, r in {"poem": {}, "wish": {"practical": .15, "topics": ["learning"]}, "how-to lanes": {"practical": 1, "topics": ["cleanliness"]}, "how-to school": {"practical": 1, "topics": ["learning"]},
                 "how-to peace": {"practical": 1, "topics": ["trade"], "acts": ["peace offer"]}, "how-to fields": {"practical": 1, "topics": ["land"], "acts": ["clear woods"]},
                 "how-to vaccinate": {"practical": 1, "topics": ["medicine"], "idea": "vaccination", "told": "full"}}.items():
        score, p, got[k] = value(t, "a b c d e", {**NOTHING, **r}, everyone("C"), [])
        print(f"{k:17} score {score:+5.1f}  " + "  ".join(f"{a} {b:+.1f}" for a, b in p.items()) + f"  worth of joining {got[k]:+.1f}")
    assert got["poem"] <= 0 and got["wish"] < min(v for k, v in got.items() if k.startswith("how")) and min(v for k, v in got.items() if k.startswith("how")) > 0

    # a speech is scored on what the people would likely do, not on one roll
    sure = {n: {"trust": "C", "fear": "C", "do": "A", "words": "", "sure": {"trust": {"C": 1.0}, "fear": {"C": 1.0}, "do": {"A": .5, "D": .5}}} for n in GROUPS}
    half = settle(t, sure, {**NOTHING, "practical": 1, "topics": ["food"]}, expected=True)["effort"]
    assert abs(half - .5) < 1e-9 and settle(t, sure, {**NOTHING, "practical": 1, "topics": ["food"]})["effort"] == 0

    # every choice needs a reason
    scared = {**t, "groups": {n: {**g, "fear": .8, "trust": .05} for n, g in t["groups"].items()}}
    warm = {**t, "groups": {n: {**g, "fear": .1, "trust": .6} for n, g in t["groups"].items()}}
    threat, clear_kind = {**NOTHING, "threatening": .9}, {**NOTHING, "practical": .8, "warm": .6, "topics": ["food"]}
    assert allowed(scared, "clergy", NOTHING) == {"trust": ["C", "D"], "fear": ["C"], "do": ["A", "B"]}  # empty words: some doubt, but no new fear and no demon
    assert allowed(scared, "clergy", threat) == {"trust": ["C", "D", "E"], "fear": ["C", "D", "E"], "do": ["A", "B", "F"]}
    assert allowed(warm, "clergy", clear_kind) == {"trust": ["B", "C"], "fear": ["A", "B", "C"], "do": ["A", "B", "C", "D", "E"]}
    helped = {**warm, "life": {**warm["life"], "clergy": {**warm["life"]["clergy"], "last": "fruit"}}}
    assert "A" in allowed(helped, "clergy", clear_kind)["trust"] and "A" not in allowed(helped, "clergy", threat)["trust"]

    # what each choice is graded on
    good, bad = (lessons(allowed(warm, "clergy", clear_kind), w, clear_kind) for w in (8, -8))
    assert good["do"]["D"] > 0 > good["do"]["B"] and bad["do"]["B"] > 0 > bad["do"]["D"] and good["trust"]["B"] > 0 > bad["trust"]["B"]
    assert max(good["fear"], key=good["fear"].get) == "A" and good["fear"] == bad["fear"]  # useless advice is no cause for fear
    scary = lessons({"trust": list(TRUST), "fear": list(FEAR), "do": list(DO)}, 0, threat)
    assert max(scary["fear"], key=scary["fear"].get) == "E" and scary["do"]["F"] > 0 and scary["trust"]["E"] > 0
    assert lessons({"do": ["F"]}, -8, clear_kind)["do"]["F"] < 0  # bad advice makes a fool, not a demon

    # the three parts
    assert parts("THINK\nThey refused.\nSAY\n\"Dig a drain.\"\nREMEMBER\nDrains, then a school.") == ("They refused.", "Dig a drain.", "Drains, then a school.", [])
    assert parts("**SAY:** Dig a drain.\n**REMEMBER:** drains") == ("", "Dig a drain.", "drains", ["THINK"])
    assert parts("Just talking with no headings.")[1:] == ("", "", ["THINK", "SAY", "REMEMBER"])
    assert repeated("the hill people are not enemies", ["I hear you the hill people are not enemies"]) == 1 and repeated("dig a drain down each lane", ["sow clover in the field now"]) == 0
    assert abs(kl([.5, .5], [.5, .5])) < 1e-9 and kl([.9, .1], [.5, .5]) > 0

    # with the voice gone, what was only told fades; keepers and records hold it
    helped = {**t, "skills": {k: min(1, v + .3) for k, v in t["skills"].items()}}
    kept = {**helped, "keepers": KEEPERS, "kept": list(t["skills"]), "writing": 1.0}
    assert dark(helped)["keep"] == DARK_FADE and dark(kept)["keep"] == WRITTEN_FADE
    twin = twin_of(5, 0)
    assert lasting(twin, twin) is None and lasting(kept, twin) > lasting(helped, twin) > 0
    acted = {**helped, "followed": "learning"}
    grown = carry({**acted}, {**NOTHING, "topics": ["craft"]}, {"teach": .9, "write": .9, "spoken": 1, "same": 0}, 1.0)
    assert grown["keepers"] > 0 and grown["kept"] == ["craft"] and grown["writing"] > 0
    assert "keepers" not in carry({**helped, "followed": None}, NOTHING, {"teach": .9, "write": .9}, 1.0)  # advice nobody acted on leaves nothing
    print(f"lasting without keepers {lasting(helped, twin):.0%}, with keepers and records {lasting(kept, twin):.0%}")

    # disappointment is work that came to nothing, and twice closes their ears; a few hands on clear advice is not nothing
    few = {n: {**c, "do": "C" if n in ("clergy", "officials") else "A"} for n, c in everyone("A").items()}
    assert all(x["last"] == "fruit" for n, x in live(warm, {"to": "everyone", "words": "a"}, clear_kind, few)["life"].items() if n in ("clergy", "officials"))
    fooled = warm
    for _ in range(3): fooled = live(fooled, {"to": "everyone", "words": "a"}, NOTHING, everyone("D"))
    assert all(x["shut"] and x["burned"] >= 2 and x["last"] == "nothing" for x in fooled["life"].values()) and allowed(fooled, "clergy", NOTHING)["do"] == ["A", "B"]
    assert "E" in allowed(fooled, "clergy", NOTHING)["trust"]

    with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(None):
        a = run(6, 2, 5, Path(d) / "a", "", minds=Pretend())
        run(3, 2, 5, Path(d) / "b", "", minds=Pretend())
        b = run(6, 2, 5, Path(d) / "b", "", minds=Pretend())  # stopped after three years, then went on
        text, table = (Path(d) / "a" / "diary.md").read_text(encoding="utf-8"), (Path(d) / "a" / "summary.md").read_text(encoding="utf-8")
    assert any(x["parts"]["repeats"] <= -7.2 for r in a for x in r["tries"] if x["words"] in [y["said"]["words"] for y in a[max(0, r["year"] - 4):r["year"] - 1]])  # the clerk's "same advice" counts
    assert a[-1]["town"] == b[-1]["town"] and len(b) == 6 and "## Year 6" in text and "**The town now:**" in text and table.count("\n") == 8
    print("\n".join(atheon_prompt(a[2]["town"], a[:3])), "\n\n", "\n".join(group_prompt(a[2]["town"], "farmers", "Dig a drain.", allowed(a[2]["town"], "farmers", NOTHING))), "\n", text[-2200:], "\n", table)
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
    a.add_argument("--alone", action="store_true", help="for a finished run in --out: how far its town could go on without the voice, year by year")
    a = a.parse_args()
    if a.check: check()
    elif a.alone:
        for r in map(json.loads, (a.out / "years.jsonl").read_text(encoding="utf-8").splitlines()):
            x = lasting(r["town"], twin_of(a.seed, r["town"]["year"]))
            print(f"year {r['year']}: lead after ten silent years {'-' if x is None else f'{x:.0%}'} of today's")
    else: run(a.years, a.tries, a.seed, a.out, a.model, not a.frozen, keep=a.keep)
