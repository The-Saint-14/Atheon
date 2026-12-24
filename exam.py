"""Did he learn? The two saved versions and the untrained model in the same new towns, one shared baseline.

    python exam.py --check
    python exam.py --half 0 --saved <folder with learn-rule and learn-chosen> --out <folder>     one GPU's half of the towns
    python exam.py --sum <folder>                                                               both halves together

Fixed before it ran (24 Dec 2026): 60 towns nobody has practised or been examined in, 4 speeches each, year 1, no memory.
The question is whether both versions together beat the untrained model. Yes only if the gain is larger than its give-or-take.
Each GPU puts all three through its own towns, in turning order, so neither a GPU nor the hour can favour one of them.
"""
import argparse
import json
import statistics
from pathlib import Path

import loop
import nvidia_call
import train

WHO, TOWNS, DRAFTS, CHUNK, FIRST = ("untrained", "learn-rule", "learn-chosen"), 60, 4, 6, 20000


def half(minds, folk, saved, out, which, towns=TOWNS):
    out.mkdir(parents=True, exist_ok=True)
    log = out / f"half{which}.jsonl"
    for c, first in enumerate(range(which * CHUNK, towns, 2 * CHUNK)):
        for k in range(3):
            who = WHO[(c + k + which) % 3]
            if who != "untrained": train.put_on(minds, saved / who / "best")
            scores, said = train.exam(minds, folk, FIRST + first, min(CHUNK, towns - first), DRAFTS, who != "untrained")
            with log.open("a", encoding="utf-8") as f: f.write(json.dumps({"who": who, "first": first, "scores": scores, "said": said}) + "\n")
            print(f"towns {first + 1}-{first + len(scores)}, {who}: {sum(scores) / len(scores):+.2f}", flush=True)


def total(out):
    by = {w: {} for w in WHO}
    for f in sorted(out.glob("half*.jsonl")):
        for r in map(json.loads, f.read_text(encoding="utf-8").splitlines()):
            for i, s in enumerate(r["scores"]): by[r["who"]][r["first"] + i] = s
    towns = sorted(set.intersection(*(set(d) for d in by.values())))
    base = [by["untrained"][t] for t in towns]
    mine = {w: [by[w][t] for t in towns] for w in WHO[1:]}
    mine["both together"] = [statistics.mean(x) for x in zip(*mine.values())]
    print(f"{len(towns)} towns | untrained {statistics.mean(base):+.2f}")
    for w, xs in mine.items():
        gain, error = train.compare(xs, base)
        print(f"{w}: {statistics.mean(xs):+.2f}, gain {gain:+.2f} give or take {error:.2f}, better in {sum(x > b for x, b in zip(xs, base))} of {len(towns)}")
    gain, error = train.compare(mine["learn-rule"], mine["learn-chosen"])
    print(f"rule against Atheon's picks: {gain:+.2f} give or take {error:.2f}")
    gain, error = train.compare(mine["both together"], base)
    print("ANSWER:", "yes, he learned" if gain > error else "no, he got worse" if gain < -error else "not shown")
    return gain


def check():
    import contextlib, io, tempfile
    import people
    loop.FUTURES, worn = 2, []
    train.put_on = lambda minds, folder: worn.append(folder.parent.name)
    with tempfile.TemporaryDirectory() as d:
        for h in (0, 1): half(train.Pretend(), people.Pretend(), Path("saved"), Path(d), h, 15)
        assert sorted(worn) == ["learn-chosen"] * 3 + ["learn-rule"] * 3, worn
        rows = [json.loads(l) for f in Path(d).glob("half*") for l in f.read_text().splitlines()]
        for r in rows: r["scores"] = [{"untrained": 0, "learn-rule": 1, "learn-chosen": 3}[r["who"]] + .1 * (i % 2) for i in range(len(r["scores"]))]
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
        half(minds, train.Folk(minds), x.saved, x.out, x.half)
