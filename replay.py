"""Was it the voice or the luck? Replays a finished local.py run's speeches and reactions under many other runs of luck,
each beside a silent twin. No model calls. The reactions stay as recorded, so this measures the work done, not new conversations.

    python replay.py runs/opus56b
"""
import json
import statistics as st
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import learn
import loop
import people
from town import step

LUCKS = 2000


def one(job):
    records, start, luck = job
    a = {**start, "seed": luck}
    b, dead = a, [0, 0]
    for r in records:
        read = people.settle(a, {n: [h] for n, h in r["lived"].items()}, r["read"]) if r["said"]["words"] else {}
        a = step(a, r["said"], read)
        a["keepers"], a["writing"] = r["town"].get("keepers", 0), r["town"].get("writing", 0)
        b = step(b, learn.SILENCE, {})
        dead = [dead[0] + sum(a["deaths"].values()), dead[1] + sum(b["deaths"].values())]
    return a["people"] - b["people"], dead[0] - dead[1], loop.progress(a) - loop.progress(b), len(a["works"]) - len(b["works"])


if __name__ == "__main__":
    records = [json.loads(x) for x in (Path(sys.argv[1]) / "years.jsonl").read_text(encoding="utf-8").splitlines()]
    start = people.start(1826)
    with ProcessPoolExecutor(4) as pool: rows = list(pool.map(one, [(records, start, i) for i in range(LUCKS)], chunksize=50))
    for name, xs in zip(("people", "deaths", "progress", "inventions"), zip(*rows)):
        m, se = st.mean(xs), st.stdev(xs) / len(xs) ** .5
        print(f"{name}: voice minus silent {m:+.3f} (95% range of the mean {m - 1.96 * se:+.3f} to {m + 1.96 * se:+.3f}); "
              f"voice higher in {sum(x > 0 for x in xs) / len(xs):.0%}, lower in {sum(x < 0 for x in xs) / len(xs):.0%}")
