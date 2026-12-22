"""Atheon learns from people it cannot sway by changing them: his weights change every year, theirs never do.

    python train.py --check
    python train.py --master                                   the judge on answers whose meaning is known (a GPU)
    python train.py --years 25 --out runs/learn                goes on from where it stopped if the folder exists
    python train.py --years 25 --out runs/control --still      the same Atheon, never learning: what training is measured against
    python train.py --exam 8 --out runs/learn                  did he learn, or only remember? New towns, no memory, with and without his learned weights

Atheon is Qwen with a small set of learned weights. The people are a frozen model hosted by NVIDIA, answering in their own words.
The judge is Qwen without the learned weights, so it is frozen and never marks its own answers. No Claude model has any part here.
NVIDIA's trial terms: do not publish what its model writes, so the runs stay out of the repo.
"""
import argparse
import contextlib
import json
import random
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import learn
import loop
import nvidia_call
import people
from claude_call import Stop
from local import did
from town import GROUPS, step

FOLK = "nvidia/nemotron-3.5-super-vl-120b-a12b"


class Folk(people.Mind):
    """The people's words from NVIDIA, the judge's readings from Atheon's own model with his learned weights off."""

    def __init__(self, minds):
        self.tok, self.model = minds.tok, minds.model
        self.bare = [self.tok.encode(l, add_special_tokens=False)[0] for l in learn.LETTERS]
        self.yes_no = [self.tok.encode(w, add_special_tokens=False)[0] for w in ("Yes", "No")]

    def write(self, prompts, longest):
        with ThreadPoolExecutor(8) as pool: return list(pool.map(lambda p: nvidia_call.ask(*p, FOLK, people.TEMP)[0], prompts))

    def lean(self, prompts, sizes, batch=8):
        self.model.eval()
        with self.model.disable_adapter(): return super().lean(prompts, sizes, batch)


def worth(town, words, read, heard, before, quiet, same, missing, drift):
    """One draft's score, from how the people really took it. The same parts as loop.value."""
    full = people.settle(town, heard, read)
    real = loop.ahead(town, {"to": "everyone", "words": words or "..."}, full)
    parts = {k: real[k] - quiet[k] for k in quiet}
    parts["goodwill"] = 10 * sum(x["trust"] - x["fear"] for x in full["people"].values()) / len(GROUPS)
    parts["repeats"] = -8 * max(loop.repeated(words, before), same)
    parts["wasted"] = -70 * full["waste"]
    parts["format"], parts["drift"] = -loop.FORMAT * len(missing), -loop.ATHEON_DRIFT * max(0.0, drift)
    return sum(parts.values()), parts


def one_year(minds, folk, town, records, twin, tries, learning, seed):
    began = time.time()
    start_text, tokens = minds.speak(loop.atheon_prompt(town, records), tries)
    drafts = [loop.parts(minds.tok.decode(x, skip_special_tokens=True).strip()) for x in tokens]
    says = [d[1] for d in drafts]
    drift = minds.drift(start_text, tokens) if learning and records else [0.0] * tries
    reads = minds.note(says)
    looks = minds.look(says, [r["said"]["words"] for r in records if r["said"]["words"]][-3:])
    heard = [people.hear(folk, town, s) for s in says]
    earlier, quiet = [r["said"]["words"] for r in records[-10:]], loop.ahead(town, learn.SILENCE, {})
    got = [worth(town, says[i], reads[i], heard[i], earlier, quiet, learn.graded(looks[i]["same"], learn.LOOKS["same"][1]), drafts[i][3], drift[i]) for i in range(tries)]
    think, say, keep, missing = drafts[0]  # the town lives the first draft, never the best: the score must not leak into the town
    new, r = people.live(folk, town, say, reads[0], heard[0], random.Random(f"train-{seed}-{town['year']}"))
    new["heard"] = {n: [h["words"], did(h["hands"])] for n, h in r["lived"].items()}
    sway = {n: g["sway"] for n, g in new["groups"].items()}
    def mean(f): return round(sum(s * f(n) for n, s in sway.items()) / sum(sway.values()), 3)
    joined = mean(lambda n: min(1, max(0, r["lived"][n]["hands"])))
    new = loop.carry(new, reads[0], looks[0], joined)
    twin = step(twin, learn.SILENCE, {})
    moved = minds.teach_atheon(start_text, tokens, [g[0] for g in got]) if learning else {}  # last: a year that fails half way has taught nothing
    return new, twin, {"year": new["year"], "said": {"to": "everyone", "words": say, "why": think, "remember": keep}, "missing": missing, "read": reads[0],
                       "lived": r["lived"], "town": new, "twin": twin, "moved": moved, "drift": drift[0], "seconds": round(time.time() - began),
                       "tries": [{"words": says[i], "score": round(got[i][0], 3), "parts": got[i][1], "heard": heard[i]} for i in range(tries)],
                       "standing": {"trust": mean(lambda n: new["groups"][n]["trust"]), "fear": mean(lambda n: new["groups"][n]["fear"]), "acceptance": joined,
                                    "lasting": loop.lasting(new, twin), "gap": r["gap"], "lead": round(loop.progress(new) - loop.progress(twin), 4)}}


def run(minds, folk, years, tries, seed, out, learning, keep=None):
    out.mkdir(parents=True, exist_ok=True)
    log, people.HEARINGS = out / "years.jsonl", 1
    records = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
    town, twin = (records[-1]["town"], records[-1]["twin"]) if records else (people.start(seed), people.start(seed))
    if not records: town["heard"] = {}
    while town["year"] < years and town["people"]:
        if minds.torch: minds.torch.manual_seed(seed * 1000 + town["year"])
        town, twin, r = one_year(minds, folk, town, records, twin, tries, learning, seed)
        if learning: minds.save(out)
        records.append(r)
        with log.open("a", encoding="utf-8") as f: f.write(json.dumps(r) + "\n")
        s = r["standing"]
        print(f"{r['year']}: score {sum(t['score'] for t in r['tries']) / tries:+.2f}, {town['people']} people (silent {twin['people']}), trust {s['trust']:.2f}, fear {s['fear']:.2f}, "
              f"joined {s['acceptance']:.0%}, lead {s['lead']:+.3f}, lasting {s['lasting']}, drift {r['drift']}, {r['seconds']} s | {r['said']['words'][:160]!r}", flush=True)
        if keep: shutil.copytree(out, keep, dirs_exist_ok=True)
    return records


def exam(minds, folk, towns, out, drafts=2):
    """Towns he never met, year 1, nothing remembered: any difference between the two can only come from the learned weights."""
    people.HEARINGS, rows = 1, []
    for i in range(towns):
        town = {**people.start(5000 + i), "heard": {}}
        prompt, quiet, row = loop.atheon_prompt(town, []), loop.ahead(town, learn.SILENCE, {}), {}
        for who in ("learned", "untrained"):
            if minds.torch: minds.torch.manual_seed(5000 + i)
            with contextlib.nullcontext() if who == "learned" else minds.model.disable_adapter(): _, tokens = minds.speak(prompt, drafts)
            got = [loop.parts(minds.tok.decode(x, skip_special_tokens=True).strip()) for x in tokens]
            reads = minds.note([g[1] for g in got])
            row[who] = [(g[1], round(worth(town, g[1], r, people.hear(folk, town, g[1]), [], quiet, 0, g[3], 0)[0], 3)) for g, r in zip(got, reads)]
        rows.append(row)
        with (out / "exam.jsonl").open("a", encoding="utf-8") as f: f.write(json.dumps(row) + "\n")
        print(f"town {i + 1}: learned {[s for _, s in row['learned']]}, untrained {[s for _, s in row['untrained']]}", flush=True)
    gains = [sum(s for _, s in r["learned"]) / drafts - sum(s for _, s in r["untrained"]) / drafts for r in rows]
    mean = sum(gains) / len(gains)
    error = (sum((g - mean) ** 2 for g in gains) / max(1, len(gains) - 1) / len(gains)) ** .5
    print(f"EXAM: learned minus untrained {mean:+.2f} points a speech (give or take {2 * error:.2f}), better in {sum(g > 0 for g in gains)} of {len(gains)} towns")
    return rows


class PretendMinds(loop.Pretend):
    taught = 0
    class model: disable_adapter = contextlib.nullcontext
    def teach_atheon(self, start_text, tokens, scores):
        self.taught += 1
        assert len(tokens) == len(scores)
        return {"moved": 0.0, "push": 0.0}


def check():
    import tempfile
    town = people.start(1)
    quiet, read = loop.ahead(town, learn.SILENCE, {}), {"topics": ["food"], "practical": .8}
    def took(**h): return {n: [{"trust": 0, "fear": 0, "hands": 0, **h}] for n in GROUPS}
    def score(h, words="Sow clover.", **k): return worth(town, words, read, h, [], quiet, k.get("same", 0), k.get("missing", []), k.get("drift", 0))[0]
    assert score(took(hands=1)) > score(took()) > score(took(fear=.12, trust=-.1)), "help must beat being ignored, and that must beat fear"
    assert score(took(hands=1)) > score(took(hands=1), same=1) and score(took()) > score(took(), missing=["SAY"]) and score(took()) > score(took(), drift=50)
    with tempfile.TemporaryDirectory() as d:
        m = PretendMinds()
        run(m, people.Pretend(), 3, 2, 1, Path(d), True)
        got = run(m, people.Pretend(), 6, 2, 1, Path(d), True)
        assert [r["year"] for r in got] == [1, 2, 3, 4, 5, 6] and m.taught == 6, "a stopped run must go on where it was"
        run(m, people.Pretend(), 2, 1, 1, Path(d) / "still", False)
        assert m.taught == 6, "the control must not learn"
        assert len(exam(m, people.Pretend(), 2, Path(d))) == 2
    print("train.py: all checks passed")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    for flag in ("check", "master", "still"): a.add_argument(f"--{flag}", action="store_true")
    a.add_argument("--years", type=int, default=0)
    a.add_argument("--exam", type=int, default=0)
    a.add_argument("--tries", type=int, default=4)
    a.add_argument("--seed", type=int, default=1826)
    a.add_argument("--model", default="Qwen/Qwen3.5-9B")
    a.add_argument("--out", type=Path, default=Path("runs/learn"))
    a.add_argument("--keep", type=Path)
    x = a.parse_args()
    if x.check: check()
    else:
        nvidia_call.key()  # fail before the model loads, not after
        minds = loop.Minds(x.model, x.out)
        folk = Folk(minds)
        if x.master: people.test_master(folk)
        try:
            if x.years: run(minds, folk, x.years, 1 if x.still else x.tries, x.seed, x.out, not x.still, x.keep)
            if x.exam: exam(minds, folk, x.exam, x.out)
        except Stop as why: print("STOPPED:", why, "Run the same command to go on.")
