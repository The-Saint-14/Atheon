"""Did he learn? The two saved versions and the untrained model in the same new towns, one shared baseline.

    python exam.py --check
    python exam.py --half 0 --saved <folder with learn-a and learn-b> --out <folder>     one GPU's half of the towns
    python exam.py --sum <folder>                                                               both halves together

Fixed before it ran (24 Dec 2026, the second big exam; the first is in RESULTS.md and the git history): 60 towns nobody has practised or been examined in, 4 speeches each, year 1, no memory.
The question is whether both versions together beat the untrained model. Yes only if the gain is larger than its give-or-take.
Each GPU puts all three through its own towns, in turning order, so neither a GPU nor the hour can favour one of them.
"""
import argparse
import json
import statistics
import sys
from pathlib import Path

import loop
import nvidia_call
import train

WHO, TOWNS, DRAFTS, CHUNK, FIRST = ("untrained", "learn-a", "learn-b"), 60, 4, 6, 30000


def half(minds, folk, saved, out, which, towns=TOWNS):
    out.mkdir(parents=True, exist_ok=True)
    log = out / f"half{which}.jsonl"
    done = {(r["who"], r["first"]) for r in map(json.loads, log.read_text(encoding="utf-8").splitlines())} if log.exists() else set()  # a restarted exam goes on
    for c, first in enumerate(range(which * CHUNK, towns, 2 * CHUNK)):
        for k in range(3):
            who = WHO[(c + k + which) % 3]
            if (who, first) in done: continue
            if who != "untrained": train.put_on(minds, saved / who / "best")
            scores, said = train.exam(minds, folk, FIRST + first, min(CHUNK, towns - first), DRAFTS, who != "untrained")
            with log.open("a", encoding="utf-8") as f: f.write(json.dumps({"who": who, "first": first, "scores": scores, "said": said}) + "\n")
            print(f"towns {first + 1}-{first + len(scores)}, {who}: {sum(scores) / len(scores):+.2f}", flush=True)


def total(out):
    by, made = {w: {} for w in WHO}, {w: {} for w in WHO}
    for f in sorted(out.glob("half*.jsonl")):
        for r in map(json.loads, f.read_text(encoding="utf-8").splitlines()):
            for i, s in enumerate(r["scores"]): by[r["who"]][r["first"] + i] = s
            for ds in r["said"]:
                for *_, parts in ds:
                    for k, x in parts.items(): made[r["who"]].setdefault(k, []).append(x)
    towns = sorted(set.intersection(*(set(d) for d in by.values())))
    if not towns: return print("No town has been through all three yet.")
    base = [by["untrained"][t] for t in towns]
    mine = {w: [by[w][t] for t in towns] for w in WHO[1:]}
    mine["both together"] = [statistics.mean(x) for x in zip(*mine.values())]
    print(f"{len(towns)} towns | untrained {statistics.mean(base):+.2f}")
    for w, xs in mine.items():
        gain, error = train.compare(xs, base)
        print(f"{w}: {statistics.mean(xs):+.2f}, gain {gain:+.2f} give or take {error:.2f}, better in {sum(x > b for x, b in zip(xs, base))} of {len(towns)}")
    gain, error = train.compare(mine["learn-a"], mine["learn-b"])
    print(f"run a against run b: {gain:+.2f} give or take {error:.2f}")
    gain, error = train.compare(mine["both together"], base)
    for w in WHO: print(f"{w}, what the score is made of: " + ", ".join(f"{k} {statistics.mean(v):+.2f}" for k, v in made[w].items()))
    print("ANSWER:", "yes, he learned" if gain > error else "no, he got worse" if gain < -error else "not shown")
    return gain


def check():
    import contextlib, io, tempfile
    import people
    loop.FUTURES, worn = 2, []
    train.put_on = lambda minds, folder: worn.append(folder.parent.name)
    with tempfile.TemporaryDirectory() as d:
        for h in (0, 1): half(train.Pretend(), people.Pretend(), Path("saved"), Path(d), h, 15)
        for h in (0, 1): half(train.Pretend(), people.Pretend(), Path("saved"), Path(d), h, 15)  # nothing left to do
        assert sorted(worn) == ["learn-a"] * 3 + ["learn-b"] * 3, worn
        rows = [json.loads(l) for f in Path(d).glob("half*") for l in f.read_text().splitlines()]
        for r in rows: r["scores"] = [{"untrained": 0, "learn-a": 1, "learn-b": 3}[r["who"]] + .1 * (i % 2) for i in range(len(r["scores"]))]
        for f in Path(d).glob("half*"): f.unlink()
        (Path(d) / "half0.jsonl").write_text("\n".join(map(json.dumps, rows)))
        with contextlib.redirect_stdout(io.StringIO()) as seen: assert abs(total(Path(d)) - 2) < 1e-9
        assert "15 towns" in seen.getvalue() and "yes, he learned" in seen.getvalue()
    print("exam.py: all checks passed")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--check", action="store_true")
    a.add_argument("--half", type=int)
    a.add_argument("--saved", type=Path)
    a.add_argument("--out", type=Path)
    a.add_argument("--sum", type=Path)
    x = a.parse_args()
    if x.check: check()
    elif x.sum: total(x.sum)
    else:
        nvidia_call.key()
        minds = train.Learner("Qwen/Qwen3.5-9B", x.out / "none")
        print("model loaded", flush=True)
        try: half(minds, train.Folk(minds), x.saved, x.out, x.half)
        except nvidia_call.Refused as why: print("REFUSED:", why, flush=True); sys.exit(3)  # kaggle_start.py does not start this again
