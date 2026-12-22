"""What makes up the scores of train.py runs, year by year (mean over the drafts), and the drafts themselves.

    python report.py runs/learn runs/control          tables
    python report.py runs/learn --drafts 7            every draft of year 7, its score and what the people said
"""
import json
import sys
from pathlib import Path

args = [a for a in sys.argv[1:] if not a.startswith("--")]
if "--drafts" in sys.argv:
    folder, year = args[0], int(args[1])
    r = next(r for r in map(json.loads, (Path(folder) / "years.jsonl").open(encoding="utf-8")) if r["year"] == year)
    for t in r["tries"]:
        print(f"\n[{t['score']:+.2f}] {t['words']}\n  " + ", ".join(f"{k} {v:+.1f}" for k, v in t["parts"].items()))
        for n, (h,) in t["heard"].items(): print(f"  {n} {h['trust']:+.2f}/{h['fear']:+.2f}/{h['hands']:+.1f}: {h['words'][:150]}")
else:
    for folder in args:
        print(f"== {folder}\nyear score spread | protect advance carry good repeat waste format drift | words push")
        for r in map(json.loads, (Path(folder) / "years.jsonl").open(encoding="utf-8")):
            ts, s = r["tries"], [t["score"] for t in r["tries"]]
            def m(k): return sum(t["parts"].get(k, 0) for t in ts) / len(ts)
            print(f"{r['year']:3} {sum(s) / len(s):+6.2f} {max(s) - min(s):5.1f} | " + " ".join(f"{m(k):+6.1f}" for k in ("protect", "advance", "carry on", "goodwill", "repeats", "wasted", "format", "drift"))
                  + f" | {sum(len(t['words'].split()) for t in ts) / len(ts):3.0f} {(r.get('moved') or {}).get('push') or 0:.2f}")
