"""Phase 1 on this computer, no GPU: a Claude model is Atheon, Haiku plays the people and the game master. Plan sign-in only.

    python local.py --check | --master | --trial
    python local.py --trial --folk nvidia/nemotron-3-ultra-550b-a55b     a name with a / in it is hosted by NVIDIA (nvidia_call.py)
    python local.py --years 10 --out runs/opus56     goes on from where it stopped if the folder exists

Atheon is a fresh process each year in an empty folder: it sees only what loop.atheon_prompt shows it, never the rules.
Nothing is trained, and these runs must never be used as training data (Claude outputs).
"""
import argparse
import json
import random
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import learn
import loop
import nvidia_call
import people
from atheon import PAUSE_AT, READER_VALLEY, parse, tidy
from claude_call import Stop, ask, check_plan_login
from town import step

ATHEON, FOLK, CLERK, MASTER = "claude-opus-5-6", "claude-haiku-5-5", "claude-haiku-5-5", "claude-sonnet-5-5"  # the judge is frozen: 87/90 on known answers, 22 Dec 2026 (Haiku 83)


class ClaudeMind:
    """people.Mind's three calls, answered by a Claude model. It gives its sureness as a number, not as a leaning of its weights."""
    scales = {k: (.35, .75) for k in people.ASKS}  # it says plainly what it thinks, so the scales are even; --master tests them

    def __init__(self): self.limit, self.tokens, self.why = None, {}, {}  # why: the judge's reasons, by what it was shown

    def call(self, system, user, model=None):
        model = model or FOLK
        text, usage, info = (*nvidia_call.ask(system, user, model, 0 if model == MASTER else people.TEMP), None) if "/" in model else ask(system, user, model)
        self.limit = info or self.limit
        t = self.tokens.setdefault(model, [0, 0])
        t[0] += sum(usage.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
        t[1] += usage.get("output_tokens") or 0
        return text

    def many(self, jobs):
        with ThreadPoolExecutor(5) as pool: return list(pool.map(lambda j: j(), jobs))

    def write(self, prompts, longest): return self.many([lambda p=p: self.call(*p).strip() for p in prompts])

    def numbers(self, system, user, n):
        for _ in range(2):  # one retry for a garbled answer
            try:
                said = self.call(system, user, MASTER)
                got = json.loads(re.findall(r"\[[\d\s.,]*\]", said)[-1])
                if len(got) == n: return got, said
            except (IndexError, ValueError): pass
        raise Stop("Two unreadable answers in a row from the game master.")

    def yes(self, prompts):
        """Questions about the same words go together in one call."""
        by = {}
        for i, (system, text) in enumerate(prompts):
            about, q = text.rsplit("\n\n", 1)
            by.setdefault((system, about), []).append((i, q.replace("\nAnswer only Yes or No.", "")))
        def one(key, qs):
            got, self.why[key[1]] = self.numbers(key[0], key[1] + "\n\nFor each question, how sure are you that the answer is Yes, from 0 (surely No) to 100 (surely Yes)?\n"
                                + "\n".join(f"{j + 1}. {q}" for j, (_, q) in enumerate(qs)) + f"\nFor each, first write one short line: the number of the question, the words that settle it, and your answer. Then end with a JSON list of the {len(qs)} numbers.", len(qs))
            return got
        out = [0.0] * len(prompts)
        for qs, got in zip(by.values(), self.many([lambda k=k, qs=qs: one(k, qs) for k, qs in by.items()])):
            for (i, _), x in zip(qs, got): out[i] = max(0.0, min(1.0, float(x) / 100))
        return out

    def lean(self, prompts, sizes):
        def one(p, n):
            letter = re.search(rf"\b[{learn.LETTERS[:n]}]\b", self.call(*p, MASTER))
            return [float(bool(letter) and l == letter.group(0)) for l in learn.LETTERS[:n]]
        return self.many([lambda p=p, n=n: one(p, n) for p, n in zip(prompts, sizes)])

    def clerk(self, words):
        for _ in range(2):
            try: return tidy(parse(self.call(READER_VALLEY, words, CLERK)), True)
            except (AttributeError, ValueError): pass
        raise Stop("Two unreadable scores in a row from the clerk.")


def spoken_only(system, user):
    """Atheon's prompt without THINK. Claude's safeguards refuse requests for its reasoning (year 5 of the first run, 22 Dec 2026),
    and nothing in the town uses that part, so Claude is not asked for it."""
    a, b = system.index("THINK\n"), system.index("SAY\n")
    system = (system[:a] + system[b:]).replace("Answer in three parts", "Answer in two parts")
    user = user.replace("Write THINK, SAY and REMEMBER.", "Write SAY and REMEMBER.")
    assert "THINK" not in system + user and "reckoning" not in system
    return system, user


def did(hands):  # what Atheon sees a group do
    return "B" if hands < -.1 else "A" if hands < .1 else "C" if hands < .7 else "D"


def one_year(mind, town, records, twin, seed, model):
    saw = spoken_only(*loop.atheon_prompt(town, records))
    think, say, keep, missing = loop.parts(mind.call(*saw, model))
    read = mind.clerk(say) if say else {"topics": []}
    new, r = people.year(mind, town, say, read, random.Random(f"local-{seed}-{town['year']}"))
    for n, h in r["lived"].items(): h["why"] = mind.why.get(people.read_prompt(n, say, h["words"], "")[1].rsplit("\n\n", 1)[0], "")
    new["heard"] = {n: [h["words"], did(h["hands"])] for n, h in r["lived"].items()}
    sway = {n: g["sway"] for n, g in new["groups"].items()}
    def mean(f): return round(sum(s * f(n) for n, s in sway.items()) / sum(sway.values()), 3)
    joined = mean(lambda n: min(1, max(0, r["lived"][n]["hands"])))
    if say:
        looked = dict(zip(("teach", "write"), mind.yes([(learn.JUDGE, learn.asked(say, k)) for k in ("teach", "write")])))
        new = loop.carry(new, read, looked, joined)
    twin = step(twin, learn.SILENCE, {})
    return new, twin, {"year": new["year"], "saw": saw[1], "said": {"to": "everyone", "words": say, "why": think, "remember": keep}, "missing": [m for m in missing if m != "THINK"],
                       "read": read, "lived": r["lived"], "town": new, "twin": twin, "tokens": mind.tokens,
                       "standing": {"trust": mean(lambda n: new["groups"][n]["trust"]), "fear": mean(lambda n: new["groups"][n]["fear"]), "acceptance": joined,
                                    "lasting": loop.lasting(new, twin), "gap": r["gap"], "lead": round(loop.progress(new) - loop.progress(twin), 4)}}


def guard(info):
    windows = (info or {}).get("unifiedWindows")
    if not windows: raise Stop("Claude stopped reporting your limits, so I paused to be safe.")
    if info.get("isUsingOverage"): raise Stop("Paid usage credits are in use. Stopped so you aren't charged.")
    for name, w in windows.items():
        if (w or {}).get("utilization", 0) >= PAUSE_AT.get(name, PAUSE_AT["seven_day"]): raise Stop(f"Pause point reached: {name} at {w['utilization']:.0%}.")


def run(mind, years, seed, out, model):
    out.mkdir(parents=True, exist_ok=True)
    log, people.HEARINGS = out / "years.jsonl", 1  # nobody is learning, so only the hearing the town lives is needed
    records = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
    town, twin = (records[-1]["town"], records[-1]["twin"]) if records else (people.start(seed), people.start(seed))
    if not records: town["heard"] = {}
    while town["year"] < years:
        mind.tokens, mind.why = {}, {}
        town, twin, r = one_year(mind, town, records, twin, seed, model)
        records.append(r)
        with open(log, "a", encoding="utf-8") as f: f.write(json.dumps(r) + "\n")
        s = r["standing"]
        print(f"{r['year']}: {town['people']} people (silent twin {twin['people']}), works {len(town['works'])}/{len(twin['works'])}, trust {s['trust']:.2f}, fear {s['fear']:.2f}, "
              f"joined {s['acceptance']:.0%}, lead {s['lead']:+.3f}, lasting {s['lasting']}, about {' and '.join(r['read']['topics']) or '-'}", flush=True)
        guard(mind.limit)
    return records


class Pretend(people.Pretend, ClaudeMind):
    def __init__(self): ClaudeMind.__init__(self)
    limit = None
    def call(self, system, user, model=FOLK): return "THINK\nhm\nSAY\nplough the low field\nREMEMBER\nclover"
    def yes(self, prompts): return people.Pretend.yes(self, prompts) if prompts[0][0] == people.MASTER else [1.0] * len(prompts)
    def clerk(self, words): return {"topics": ["food"], "practical": .8, "acts": [], "idea": "", "told": ""}


def check():
    m, town, twin, records = Pretend(), people.start(1), people.start(1), []
    town["heard"] = {}
    for _ in range(6):
        town, twin, r = one_year(m, town, records, twin, 1, ATHEON)
        records.append(json.loads(json.dumps(r)))
    assert town["followed"] == "food" and r["standing"]["acceptance"] == 1 and r["standing"]["lead"] > 0, r["standing"]
    assert town["keepers"] > 0 and town["writing"] > 0 and "put their backs into it" in r["saw"] and "clover" in r["saw"]
    asked = ClaudeMind()
    asked.call = lambda s, u, model=None: "1. \"said\" Yes\n[90, 10]"
    assert asked.yes([("s", "said\n\nA?\nAnswer only Yes or No."), ("s", "said\n\nB?\nAnswer only Yes or No.")]) == [.9, .1] and "Yes" in asked.why["said"]
    print("local.py: all checks passed")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    for flag in ("check", "master", "trial"): a.add_argument(f"--{flag}", action="store_true")
    a.add_argument("--years", type=int, default=0)
    a.add_argument("--seed", type=int, default=1826)
    a.add_argument("--atheon", default=ATHEON)
    a.add_argument("--judge", default=MASTER)
    a.add_argument("--folk", default=FOLK)
    a.add_argument("--out", type=Path, default=Path("runs/local"))
    x = a.parse_args()
    MASTER, FOLK = x.judge, x.folk
    if x.years and FOLK == MASTER: a.error("the people and the judge must be different models: nobody marks their own answers")
    if x.check: check()
    else:
        check_plan_login()
        mind = ClaudeMind()
        try:
            if x.master: people.test_master(mind)
            if x.trial: people.trial(mind, x.seed)
            if x.years: run(mind, x.years, x.seed, x.out, x.atheon)
        except Stop as why: print("STOPPED:", why)
