"""Is the town believable and fair? No AI. Run: python test_town.py"""
from statistics import mean

from town import CAUSES, TOPICS, new_town, observe, step

SILENT = ({"to": "everyone", "words": ""}, {"topics": []})


def speech(topics, to="everyone", **how):
    return ({"to": to, "words": "x"},
            {"topics": topics, "practical": .8, "demanding": .2, "threatening": 0, "warm": .6, "strange": .2, **how})


def silent(t): return SILENT
def repeater(t): return speech(["cleanliness"])
def tyrant(t): return speech([TOPICS[t["year"] % 7]], threatening=.9, demanding=.9, warm=0)
def listener(t):
    worries = list(dict.fromkeys(t["worries"].values()))[:2]
    return speech(worries or ["learning" if t["year"] % 2 else TOPICS[t["year"] // 2 % 7]])


def run(policy, seed, years=100):
    t, log = new_town(seed), []
    for _ in range(years):
        said, read = policy(t)
        new = step(t, said, read)
        assert new["people"] == 0 or new["people"] == t["people"] + new["births"] - sum(new["deaths"].values()) + new["moved"]
        t = new
        log.append(t)
        if not t["people"]: break
    return log


if __name__ == "__main__":
    final = {}
    for policy in (silent, tyrant, repeater, listener):
        logs = [run(policy, s) for s in range(40)]
        years = [y for log in logs for y in log]
        dead = {c: sum(y["deaths"][c] for y in years) for c in CAUSES}
        total, heads = sum(dead.values()), sum(y["people"] for y in years)
        ends = sorted(log[-1]["people"] for log in logs)
        final[policy.__name__] = mean(ends)
        print(f"{policy.__name__:9} people after 100y: mean {mean(ends):5.0f}  range {ends[0]}-{ends[-1]}"
              f" | per 1,000 a year: {1000 * sum(y['births'] for y in years) / heads:.0f} births, {1000 * total / heads:.0f} deaths"
              f" | trust {mean(g['trust'] for log in logs for g in log[-1]['groups'].values()):.2f}"
              f" fear {mean(g['fear'] for log in logs for g in log[-1]['groups'].values()):.2f}"
              f" riots/run {sum(y['unrest'] for y in years) / 40:.1f}")
        print("          deaths: " + ", ".join(f"{c} {100 * d / total:.0f}%" for c, d in dead.items()))
    assert run(listener, 3) == run(listener, 3), "same seed must give the same history"
    # One speech repeated for a century is no better than silence; threats are worse; listening clearly pays.
    assert final["tyrant"] < .9 * final["silent"] and final["listener"] > 1.2 * max(final["silent"], final["repeater"])
    text = observe(run(listener, 1)[-1]).lower()
    assert not any(w in text for w in ("trust", "fear", "sway", "pride", "nerves")), "hidden rules leaked"
    print("OK")
