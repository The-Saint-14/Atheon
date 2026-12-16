"""Does the history town behave like England? No AI. Run: python test_history.py

Only deaths in 1827-45 were used to set the town up (SICKNESS_THEN). Deaths after 1845 are the test.
Births follow the records to 1876; the fall after that comes from a rule about schooling, shaped on the same records.
"""
from statistics import mean

import history as h
from test_town import SILENT
from town import WORKS, new_town, observe, step


def run(seed, years=99, policy=lambda t: SILENT):
    t, log = new_town(seed, "history"), []
    for _ in range(years):
        t = step(t, *policy(t))
        log.append(t)
    return log


def death_rate(logs, a, b):
    """Per 1,000 a year, without war deaths: the official figures leave out soldiers who died abroad."""
    rows = [log[y - 1827] for log in logs for y in range(a, b + 1)]
    return 1000 * sum(sum(t["deaths"].values()) - t["deaths"]["violence"] for t in rows) / sum(t["people"] for t in rows)


if __name__ == "__main__":
    logs = [run(s) for s in range(40)]
    early = mean(h.between(h.DEATHS_EARLY, y) for y in range(1827, 1846))
    print(f"1827-45 (fitted): town {death_rate(logs, 1827, 1845):.1f}, England {early:.1f}")
    miss = {}
    for (a, b), real in h.DEATHS.items():
        if a < 1846: continue
        miss[a] = death_rate(logs, a, b) - real
        print(f"{a}-{b}: town {real + miss[a]:.1f}, England and Wales {real:.1f}  ({miss[a]:+.1f})")
    for a in range(1876, 1926, 10):
        rows = [log[y - 1827] for log in logs for y in range(a, min(a + 10, 1926))]
        born, real = 1000 * sum(t["births"] for t in rows) / sum(t["people"] for t in rows), mean(h.between(h.BIRTHS, y) for y in range(a, min(a + 10, 1926)))
        print(f"births {a}s: town {born:.1f}, England and Wales {real:.1f}")
        assert abs(born - real) < 1.5
    before, after = [mean(abs(m) for a, m in miss.items() if ok(a)) for ok in (lambda a: a < 1900, lambda a: a > 1900)]
    print(f"average miss: {before:.1f} before 1900, {after:.1f} after | people by 1925: {mean(log[-1]['people'] for log in logs):.0f}")
    assert abs(death_rate(logs, 1827, 1845) - early) < .5 and before < 1.5
    assert run(3) == run(3)
    end = logs[0][-1]
    assert {w: 1826 + y for w, y in end["works"].items()} == {w: y for w, y in h.ARRIVES.items() if y <= 1925} and set(h.ARRIVES) == set(WORKS)
    assert not any(y in observe(end) for y in ("1826", "1925", "England")), "he must not be told when or where he is"
    assert new_town(1) == new_town(1, "alone")
    print("OK")
