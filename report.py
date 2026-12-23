"""What makes up the scores of train.py runs, round by round (mean over the speeches), and the speeches themselves.

    python report.py runs/learn-chosen runs/learn-fixed     tables
    python report.py runs/learn-chosen 7 --drafts           every speech of round 7, its score and what the people said
"""
import json
import sys
from pathlib import Path

PARTS = ("protect", "advance", "carry on", "goodwill", "repeats", "wasted", "format")


def rounds(folder): return [json.loads(l) for l in (Path(folder) / "rounds.jsonl").read_text(encoding="utf-8").splitlines()]


args = [a for a in sys.argv[1:] if not a.startswith("--")]
if "--drafts" in sys.argv:
    r = next(r for r in rounds(args[0]) if r["round"] == int(args[1]))
    for i, place in enumerate(r["drafts"]):
        for t in place:
            print(f"\n[town {i + 1}, {t['score']:+.2f}] {t['words']}\n  " + ", ".join(f"{k} {v:+.1f}" for k, v in t["parts"].items()))
            for n, (h,) in t["heard"].items(): print(f"  {n} {h['trust']:+.2f}/{h['fear']:+.2f}/{h['hands']:+.1f}: {h['words'][:150]}")
else:
    for folder in args:
        print(f"== {folder}\nround score | " + " ".join(f"{k:>8}" for k in PARTS) + " | step far seconds")
        for r in rounds(folder):
            ts = [t for place in r["drafts"] for t in place]
            print(f"{r['round']:5} {r['marks']['score']:+5.2f} | " + " ".join(f"{sum(t['parts'][k] for t in ts) / len(ts):+8.2f}" for k in PARTS) + f" | {r['step']} {r['far']:+.3f} {r['seconds']}")
