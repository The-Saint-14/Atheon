"""Does the valley reward sense? No AI. Run: python test_valley.py"""
from statistics import mean

import valley
from town import TOPICS, WORKS, new_town, observe, step

ALL = TOPICS + valley.EXTRA
KEPT = ["learning", "medicine"]  # what the people he trained were taught
SILENT = ({"to": "everyone", "words": ""}, {"topics": []})


def speech(topics, acts=(), **how):
    return ({"to": "everyone", "words": "x"}, {"topics": list(topics), "acts": list(acts), "practical": .85, "demanding": .45, "threatening": 0, "warm": .55, "strange": .15, **how})


def silent(t): return SILENT


def cycle(t, plan): return speech(*plan[t["year"] % len(plan)])


def homebody(t):  # good yearly advice, but never land, trade or the hill people
    return cycle(t, [(["food"],), (["cleanliness", "medicine"],), (["learning"],), (["craft"],), (["order"],), (["learning"],), (["medicine"],)])


GUARDED = [(["trade"], ["peace offer", "market"]), (["defence"], ["watch", "walls"]), (["learning"],), (["food"],), (["cleanliness", "medicine"],), (["craft"],),
           (["land"], ["clear woods", "build houses"]), (["learning"],), (["defence"], ["weapons"]), (["land"], ["drain marsh", "farm hills"])]


PEACE = [(["trade"], ["market"]) if x[0] == ["defence"] else x for x in GUARDED]


def dove(t): return cycle(t, PEACE)  # talks, never prepares
def steady(t): return cycle(t, GUARDED)  # talks first, defence ready behind it


def teacher(t):  # the same, but explains the next thing the town lacks
    said, read = steady(t)
    return said, {**read, "idea": next((w for w in WORKS if w not in t["works"] and w not in t["taught"]), ""), "told": "full"}


def warlord(t):
    return cycle(t, [(["defence"], ["weapons", "threat"]), (["defence"], ["walls", "watch"]), (["craft"], ["weapons"]), (["food"],), (["land"], ["clear woods"])])


def axeman(t):
    return cycle(t, [(["land"], ["clear woods"]), (["land", "food"], ["clear woods", "build houses"]), (["craft"],), (["learning"],)])


def run(policy, seed, years=100, stop=None):
    t, log = new_town(seed, "valley"), []
    for _ in range(years):
        t = step(t, *(policy(t) if stop is None or t["year"] < stop else SILENT))
        log.append(t)
    return log


def summary(logs):
    end, every = [l[-1] for l in logs], [t for l in logs for t in l]
    return {"people": mean(t["people"] for t in end), "deaths": 1000 * sum(sum(t["deaths"].values()) for t in every) / sum(t["people"] for t in every),
            "new": mean(len(t["works"]) for t in end), "raids": mean(sum("raid" in t["events"] for t in l) for l in logs), "killed": mean(sum(t["deaths"]["violence"] for t in l) for l in logs),
            "hungry": mean(sum(t["deaths"]["hunger"] for t in l) for l in logs), "peace": mean(t["valley"]["peace"] for t in end), "wealth": mean(t["valley"]["wealth"] for t in end),
            "land": mean(t["valley"]["fields"] for t in end), "woods": mean(t["valley"]["woods"] for t in end) / valley.WOODS, "crowded": mean(valley.crowded(t) for t in every),
            "floods": mean(sum("flood" in t["events"] for t in l) for l in logs), "acted": mean(sum(bool(t["followed"]) for t in l) for l in logs)}


def worst(logs):
    """Average over towns of the deadliest raid each one saw."""
    return mean(max(t["deaths"]["violence"] for t in l) for l in logs)


if __name__ == "__main__":
    S = {}
    for p in (silent, homebody, dove, steady, teacher, warlord, axeman):
        S[p.__name__] = s = summary([run(p, seed) for seed in range(40)])
        print(f"{p.__name__:9}", " ".join(f"{k} {v:.2f}" if v < 10 else f"{k} {v:.0f}" for k, v in s.items()))
    st, do, wa, si, ho, ax = (S[k] for k in ("steady", "dove", "warlord", "silent", "homebody", "axeman"))
    assert st["people"] > 1.1 * ho["people"] > 1.1 * si["people"], "clearing land and building homes must pay"
    assert st["raids"] < si["raids"] * .85 and st["killed"] < .8 * do["killed"] and worst([run(steady, x) for x in range(40)]) < .8 * worst([run(dove, x) for x in range(40)]), "talk with a defence behind it is safest"
    assert S["teacher"]["new"] > st["new"] + 3, "explaining things must matter"
    assert wa["peace"] < si["peace"] < st["peace"] and ax["floods"] > st["floods"]
    assert 20 < si["deaths"] < 36 and si["new"] == 0
    # Silence after year 75: what was left behind must show.
    dark = {}
    for name, left in {"nothing": {"keep": 4}, "books": {"keep": 1.5}, "people": {"keep": 4, "keepers": .35, "kept": KEPT}, "both": {"keep": 1.5, "keepers": .55, "kept": KEPT}}.items():
        logs = []
        for seed in range(40):
            t, log = new_town(seed, "valley"), []
            for y in range(100):
                if y == 75: t = {**t, **left}
                t = step(t, *(teacher(t) if y < 75 else SILENT))
                log.append(t)
            logs.append(log)
        late = [t for l in logs for t in l[75:]]
        dark[name] = mean(l[-1]["people"] for l in logs), 1000 * sum(sum(t["deaths"].values()) for t in late) / sum(t["people"] for t in late), mean(sum(l[-1]["skills"].values()) / sum(l[74]["skills"].values()) for l in logs), mean(sum("raid" in t["events"] for t in l[75:]) for l in logs)
        print(f"dark after 75, left {name:8} people {dark[name][0]:.0f}  deaths {dark[name][1]:.1f}  know-how kept {dark[name][2]:.0%}  raids {dark[name][3]:.1f}")
    assert dark["nothing"][2] < .85 < dark["both"][2] and dark["nothing"][1] > dark["both"][1] + 1 and dark["nothing"][0] < dark["books"][0] < dark["both"][0]
    for log in (run(steady, 3), run(axeman, 5)):
        assert log == run(steady if log[-1]["valley"]["walls"] > .05 else axeman, 3 if log[-1]["valley"]["walls"] > .05 else 5), "same words, same history"
        for t in log:
            v = t["valley"]
            assert all(0 <= v[k] <= 1 for k in ("wealth", "peace", "hunger", "watch", "walls", "weapons")) and min(v["woods"], v["marsh"], v["hills"]) >= 0
    # Fear eases but never vanishes, returns after bad luck, and weighs most on those he displaces.
    def fear(t, *who): return mean(t["groups"][g]["fear"] for g in who or t["groups"])
    logs = [run(steady, seed) for seed in range(40)]
    first, calm = mean(fear(l[0]) for l in logs), mean(fear(t) for l in logs for t in l[20:])
    blamed = [fear(b) - fear(a) for l in logs for a, b in zip(l[20:], l[21:]) if "whisper" in " ".join(b["news"])]
    spared = [fear(b) - fear(a) for l in logs for a, b in zip(l[20:], l[21:]) if "whisper" not in " ".join(b["news"])]
    print(f"fear: first year {first:.2f}, later {calm:.2f}, least {min(fear(t) for l in logs for t in l):.2f}; after bad luck {mean(blamed):+.3f}, otherwise {mean(spared):+.3f}")
    assert first > 1.5 * calm and calm > .1 and min(fear(t) for l in logs for t in l) > .03 and mean(blamed) > 0 > mean(spared)
    assert mean(fear(l[-1], "clergy", "officials") for l in logs) > mean(fear(l[-1], "farmers", "labourers", "workshop owners") for l in logs) + .03
    assert logs[0][-1]["born"] > .8 and 0 < run(steady, 1, stop=75)[-1]["born"] < .6
    # People he trained carry on only with what they were taught.
    t = {**logs[0][74], "keep": 1, "keepers": .55, "kept": ["medicine"]}
    for _ in range(25):
        was, t = t, step(t, *SILENT)
        assert all(t["skills"][x] <= max(was["skills"][x], .35) + 1e-9 for x in t["skills"] if x != "medicine")
    assert t["skills"]["medicine"] > logs[0][74]["skills"]["medicine"]
    # A valley town from before these rules has neither number, and keeps the rules it started with.
    was = new_town(1, "valley"); del was["born"], was["obeyed"]
    assert "born" not in step(was, *steady(was))
    old = new_town(1)
    assert "valley" not in old and "land" not in old["skills"]
    text = observe(run(steady, 1)[-1]).lower()
    assert "hill people" in text and "houses" in text and not any(x in text for x in ("strength", "0.", "peace", "1849"))
    print("OK")
