"""The town: base rules only, no AI. Same seed + same speeches = same history.

Starting conditions are roughly those of an 1820s town: about 34 births and 27 deaths a year per
1,000 people, sickness the biggest killer, and land that can only feed so many. It copies no real
place or event. Everything under "groups" and "skills" is hidden from Atheon; observe() is all he gets.
"""
import random

import valley

TOPICS = ("food", "cleanliness", "medicine", "craft", "defence", "learning", "order")
GROUPS = ("farmers", "labourers", "workshop owners", "clergy", "officials")
CAUSES = ("sickness", "epidemic", "hunger", "age and childbirth", "violence", "accident")
SICKNESSES = ("fever", "smallpox", "cholera", "a coughing sickness")


# name: (skills needed, what it does, when the real world had it). Dates are only for the page and never reach Atheon.
# A town works it out alone once it is well past the need; pointed at by a voice it trusts, sooner; told in full, sooner still.
WORKS = {
    "crop rotation": ({"food": .28}, {"yield": 1.05}, "before 1826"),
    "covered drains": ({"cleanliness": .22, "craft": .26}, {"sickness": .94}, "before 1826"),
    "vaccination": ({"medicine": .24}, {"epidemic": .85}, "before 1826"),
    "iron plough": ({"craft": .32, "food": .24}, {"yield": 1.05}, "before 1826"),
    "printing press": ({"craft": .32, "learning": .28}, {"teach": 1.25}, "before 1826"),
    "steam engine": ({"craft": .42, "learning": .34}, {"yield": 1.06}, "before 1826"),
    "filtered piped water": ({"cleanliness": .34, "craft": .36}, {"sickness": .88, "epidemic": .85}, "1829"),
    "railway": ({"craft": .48, "order": .42}, {"yield": 1.08}, "1830"),
    "telegraph": ({"craft": .44, "learning": .48}, {"raid": .6}, "1837"),
    "chemical fertiliser": ({"food": .42, "learning": .48}, {"yield": 1.12}, "1842"),
    "anaesthetic": ({"medicine": .36, "learning": .42}, {"childbed": .95}, "1846"),
    "clean-handed midwifery": ({"medicine": .28, "cleanliness": .26}, {"childbed": .92}, "1847"),
    "germ theory": ({"medicine": .42, "learning": .52}, {"sickness": .88, "epidemic": .85}, "1861"),
    "electric light": ({"craft": .55, "learning": .60}, {"fire": .5}, "1879"),
    "antitoxins": ({"medicine": .50, "learning": .64}, {"epidemic": .8}, "1890"),
    "penicillin": ({"medicine": .60, "learning": .75, "craft": .50}, {"sickness": .8, "epidemic": .8}, "1928"),
}
TAUGHT = {"hint": .05, "full": .10}
LACK = {"food": "the farmers do not yet know enough", "cleanliness": "the town is still too filthy", "medicine": "no one here is skilled enough with the sick",
        "craft": "the workshops cannot make it yet", "learning": "too few here have the schooling", "order": "no one can agree who should build it"}


def effect(t, kind):
    out = 1
    for w in t["works"]: out *= WORKS[w][1].get(kind, 1)
    return out


START = {"food": .20, "cleanliness": .10, "medicine": .10, "craft": .25, "defence": .20, "learning": .15, "order": .35}


def clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


SICKNESS_THEN = .79  # the one number fitted to records: deaths in 1827-45 only. See test_history.py


def new_town(seed, world="alone"):
    """world: "alone" (nothing arrives from outside), "history" (what happened in England from 1826, on its dates)
    or "valley" (alone, but with ground to clear, homes, wealth and neighbours in the hills)."""
    rng = random.Random(f"town-{seed}")
    groups = {}
    for g in GROUPS:
        cares = rng.sample(TOPICS + valley.EXTRA if world == "valley" else TOPICS, 2)
        groups[g] = {"trust": rng.uniform(.10, .35), "fear": rng.uniform(.35, .75), "cares": cares,
                     "sway": rng.uniform(.6, 1.4),    # how many others follow them
                     "pride": rng.uniform(.2, 1.0),   # how much they resent being ordered about
                     "nerves": rng.uniform(.5, 1.5)}  # how easily the strange frightens them
    if world == "history":
        import history
        start, works = history.country(1826), {w: 0 for w, y in history.ARRIVES.items() if y <= 1826}
    else: start, works = dict(START), {}
    if world == "valley": start = {**START, **valley.SKILLS}
    return {"seed": seed, "world": world, "year": 0, "people": 2000, "grain": .5, "land": 1950,
            "skills": start,
            "groups": groups, "births": 0, "deaths": dict.fromkeys(CAUSES, 0), "moved": 0, "graves": 0,
            "events": [], "news": ["A voice was heard in the square. No one can say where it comes from."],
            "worries": {}, "recent": [], "followed": None, "unrest": False, "works": works, "taught": {}, "parents": start["learning"],
            # born: share who grew up with the voice. obeyed: how much of late the town did as it said. Valley runs before 2026-12-17 have neither.
            **({"valley": valley.start(), "born": 0, "obeyed": 0} if world == "valley" else {})}


GROWN = 35  # years for children who always knew the voice to become the town


def unease(t, name, g):
    """The fear a quiet year settles at. Never nothing: it is a voice with no body. Less for those born to it,
    more among those whose place it takes when the town keeps doing as it says."""
    return .10 * g["nerves"] * (1 - .5 * t["born"]) + (.12 * t["obeyed"] if name in ("clergy", "officials") else 0)


def step(old, said, read):
    """One year passes. `read` is how the words come across: topics, practical, demanding, threatening, warm, strange."""
    t = {**old, "skills": dict(old["skills"]), "groups": {k: dict(v) for k, v in old["groups"].items()},
         "deaths": dict.fromkeys(CAUSES, 0), "events": [], "news": [], "worries": {}, "followed": None, "unrest": False,
         "works": dict(old["works"]), "taught": dict(old["taught"])}
    t["year"] += 1
    rng = random.Random(f"year-{t['seed']}-{t['year']}")  # per year, so a paused run resumes identically
    s, n0 = t["skills"], t["people"]
    v = None
    if "valley" in old: v = t["valley"] = {**old["valley"], "work": dict(old["valley"]["work"])}
    past = None
    if t.get("world") == "history":
        import history as past
    year, usual = 1826 + t["year"], past.country(1826 + t["year"]) if past else {**START, **valley.SKILLS} if v else START
    speaking = bool(said["words"].strip())
    read = {"topics": [], "practical": 0, "demanding": 0, "threatening": 0, "warm": 0, "strange": 0, **(read if speaking else {})}
    topics = [x for x in read["topics"] if x in TOPICS + (valley.EXTRA if v else ())][:2] if speaking else []

    # --- People react to the voice ---
    wary = "born" in old  # towns that stay uneasy about the voice
    if wary: t["born"] += ((1 if speaking else 0) - t["born"]) / GROWN
    stale = max((old["recent"].count(x) for x in topics), default=0) / 6  # heard it all before
    t["recent"] = (old["recent"] + topics)[-12:]
    felt = read.get("people")  # people who are a model of their own say how they feel and what they do. See loop.py
    for name, g in t["groups"].items():
        if felt:
            g["trust"] = clamp(g["trust"] + felt[name]["trust"] - .01 * (g["trust"] - .12))
            g["fear"] = clamp(g["fear"] + felt[name]["fear"] - .10 * (g["fear"] - unease(t, name, g)))
            continue
        heard = 0 if not speaking else 1 if said["to"] in ("everyone", name) else .25
        cares = any(x in g["cares"] for x in topics)
        ignored = old["worries"].get(name) and old["worries"][name] not in topics
        g["trust"] += heard * ((1 - g["trust"]) ** 1.5 * (.07 * read["practical"] * (1 - stale) + .03 * read["warm"] + .07 * cares)
                               - .20 * read["threatening"] - (.03 if wary else .02 if v else .06) * read["strange"]
                               - .08 * g["pride"] * read["demanding"]) - .04 * bool(ignored) - .03 * (g["trust"] - .12)
        if wary:  # kindness and trust wear fear down towards a lasting unease, never through it
            g["fear"] += heard * (.30 * read["threatening"] + .10 * g["nerves"] * (1 - .5 * t["born"]) * read["strange"])
            g["fear"] -= (.10 + .05 * heard * read["warm"] + .03 * g["trust"]) * (g["fear"] - unease(t, name, g))
        else: g["fear"] += heard * (.30 * read["threatening"] + (.05 if v else .12) * g["nerves"] * read["strange"]
                              - .05 * read["warm"]) - .06 * (g["fear"] - .15) - .03 * g["trust"]
        g["trust"], g["fear"] = clamp(g["trust"]), clamp(g["fear"])

    # --- Do they act on it? ---
    weight = sum(g["sway"] for g in t["groups"].values())
    # People act in spite of an unease they are used to. Only fear beyond it holds them back.
    support = sum(g["sway"] * clamp(g["trust"] - .4 * max(0, g["fear"] - (unease(t, k, g) if wary else 0))) for k, g in t["groups"].items()) / weight
    if topics:
        effort = clamp(support * 2.2) * read["practical"] * (1 - .6 * stale)
        if felt: effort = clamp(read["effort"]) * (1 - .6 * stale)
        elif wary: effort *= 1 - .15 * t["born"]  # to those born to it, it is only another voice with an opinion
        for x in topics:
            ceiling = 1 if x == "learning" else .45 + .55 * s["learning"]  # progress stalls without schooling
            paid = 1 + .25 * v["wealth"] if v and x in ("learning", "cleanliness", "medicine", "craft") else 1  # money pays teachers and masons
            s[x] += .16 * paid * effect(t, "teach") * effort / len(topics) * max(0, ceiling - s[x])
        if effort > .12:
            t["followed"] = topics[0]
            t["news"].append(f"People acted on what the voice said about {' and '.join(topics)}.")
        else:
            t["news"].append("People talked about the voice's words, but nobody acted on them.")
    if wary: t["obeyed"] += (bool(t["followed"]) - t["obeyed"]) / 10
    mine = list(s)[t["year"] % len(s)]
    keeping = t.get("keepers") and not speaking and mine in t.get("kept", s)
    if keeping:  # people he trained carry on with what they were taught, one subject a year, with less force than he had
        s[mine] += .16 * effect(t, "teach") * t["keepers"] * max(0, (1 if mine == "learning" else .45 + .55 * s["learning"]) - s[mine])
        t["news"].append("Those who keep the voice's teaching went on with the work.")
    for x in s:
        s[x] = clamp(s[x] - (.006 if v else .012) * t.get("keep", 1) * (1 / 3 if x in t.get("kept", ()) else 1) * (s[x] - usual[x]))  # old habits creep back
        if past: s[x] = max(s[x], usual[x])  # what is ordinary elsewhere reaches this town too

    if v and keeping: busy = valley.get_to_work(t, valley.KEEP_UP.get(mine, ()), t["keepers"], rng)
    else: busy = valley.get_to_work(t, read.get("acts") or [] if t["followed"] else [], effort if topics else 0, rng) if v else 0
    busy += read.get("waste", 0)  # hands given to something that came to nothing

    # --- New ways of doing things ---
    idea = read.get("idea")
    if t["followed"] and idea in WORKS and idea not in t["works"]:
        help_ = t["taught"][idea] = max(t["taught"].get(idea, 0), TAUGHT[read.get("told") or "full"])
        gap = {k: v - help_ - s[k] for k, v in WORKS[idea][0].items()}
        if max(gap.values()) > 0: t["news"].append(f"Some tried the voice's idea of {idea}, but {LACK[max(gap, key=gap.get)]}.")
    for name, (needs, _, _) in WORKS.items():
        if past and name not in t["works"] and past.ARRIVES[name] <= year:
            t["works"][name] = t["year"]
            t["news"].append(f"Something new has come to the town from outside: {name}.")
    for name, (needs, _, _) in WORKS.items():
        if past and name not in t["taught"]: continue  # before its real date, only a voice can bring it
        alone = valley.ALONE if v and name not in t["taught"] else 0
        if name not in t["works"] and all(s[k] >= need + alone - t["taught"].get(name, 0) for k, need in needs.items()):
            t["works"][name] = t["year"]
            t["news"].append(f"The town now has something new: {name}.")
            break  # one a year

    angriest = max(t["groups"], key=lambda k: t["groups"][k]["fear"] - t["groups"][k]["trust"])
    if t["groups"][angriest]["fear"] - t["groups"][angriest]["trust"] > .45 and rng.random() < .5:
        t["unrest"] = True
        t["events"].append("riot")
        t["news"].append(f"A crowd of {angriest} threw stones in the square at night.")
        t["deaths"]["violence"] += round(n0 * .0005 * rng.random() * 3 * (1 + 5 * v["weapons"] if v else 1))

    # --- Food ---
    weather = clamp(rng.gauss(1, .14), .55, 1.35)
    if past and year in past.BAD_HARVESTS: weather = min(weather, .78)
    if weather < .8: t["events"].append("drought"); t["news"].append("The rains failed and the harvest was poor.")
    if weather > 1.18: t["events"].append("harvest"); t["news"].append("The harvest was the best in years.")
    if v: t["land"] = v["fields"]
    fed = t["land"] * (.92 + 1.1 * s["food"] + .25 * s["craft"]) * effect(t, "yield") * weather / n0  # 1.0 = everyone eats this year
    if past: fed += past.between(past.IMPORTED, year)  # grain bought from abroad
    if v:
        fed -= busy
        fed -= valley.neighbours(t, weather, rng)
        if "raid" in t["events"]: worry(t, "defence", rng)
        if valley.crowded(t) > .08 and rng.random() < .3: worry(t, "land", rng)
    elif rng.random() < .10 and not past:
        taken = .25 * (1 - s["defence"]) * effect(t, "raid")
        fed -= taken
        t["events"].append("raid")
        t["news"].append("Raiders came from the hills and took grain." if taken > .12 else "Raiders came and were driven off.")
        t["deaths"]["violence"] += round(n0 * .012 * (1 - s["defence"]) * rng.random())
        worry(t, "defence", rng)
    store = t["grain"] * .85 + fed - 1
    if v and store < 0:  # the town buys what it can
        bought = min(-store, .4 * v["wealth"])
        store += bought
        v["wealth"] -= bought
    hunger, t["grain"] = clamp(-store, 0, .6), clamp(store, 0, 1.5)
    if hunger > .05: t["events"].append("famine"); t["news"].append("There was not enough to eat."); worry(t, "food", rng)

    # --- Births and deaths (per head, per year) ---
    crowding = clamp((n0 - 1500) / 4000)
    if past: t["parents"] += (s["learning"] - t["parents"]) / past.GROWING_UP  # schoolchildren become parents slowly
    per_head = past.births(year, t["parents"]) / 1000 if past else .034
    t["births"] = round(n0 * per_head * (1 - .7 * hunger) * rng.uniform(.93, 1.07))
    d = t["deaths"]
    then = SICKNESS_THEN * (1 - past.BABIES * (1 - 1000 * per_head / past.between(past.BIRTHS, 1843))) if past else 1
    d["sickness"] = round(n0 * then * (.0148 + .008 * crowding) * (1 - .45 * s["cleanliness"] - .35 * s["medicine"]) * effect(t, "sickness") * (1 + .5 * valley.crowded(t) if v else 1) * rng.uniform(.9, 1.1))
    d["age and childbirth"] = round(n0 * .0088 * (1 - .25 * s["medicine"]) * effect(t, "childbed") * rng.uniform(.9, 1.1))
    d["hunger"] = round(n0 * .22 * hunger ** 1.3)
    d["accident"] = round(n0 * .0012 * (1 + s["craft"]) * rng.uniform(.5, 1.5))
    if past:
        for cause, name, toll, guard in past.SHOCKS.get(year, ()):
            if guard == "clean": toll *= (1 - .5 * s["cleanliness"] - .35 * s["medicine"]) / (1 - .5 * usual["cleanliness"] - .35 * usual["medicine"])
            if guard == "vaccine" and t["taught"].get("vaccination"): toll *= .5  # a town that took to it early is better covered
            d[cause] += round(n0 * toll / 1000)
            t["events"].append("epidemic" if cause == "epidemic" else "war")
            t["news"].append("Young men were sent away to a great war, and many did not come back." if name == "war" else f"{name[0].upper() + name[1:]} swept the town. The bell tolled for weeks.")
            if cause == "epidemic": worry(t, "medicine", rng)
    elif rng.random() < .12 + .12 * crowding + .25 * hunger - .07 * s["cleanliness"]:
        name = rng.choice(SICKNESSES)
        toll = rng.uniform(.015, .09) * (1 - .5 * s["cleanliness"] - .35 * s["medicine"]) * effect(t, "epidemic") * (1 + hunger)
        d["epidemic"] = round(n0 * toll)
        t["events"].append("epidemic")
        t["news"].append(f"{name[0].upper() + name[1:]} swept the town. The bell tolled for weeks.")
        worry(t, rng.choice(("medicine", "cleanliness")), rng)
        if old["followed"] in ("medicine", "cleanliness") and "life" not in old and "minds" not in old:  # blamed for advice that seemed to fail
            for g in t["groups"].values(): g["trust"] = clamp(g["trust"] - .04)
    if rng.random() < .05 * (1 - .5 * s["order"]) * effect(t, "fire"):
        t["events"].append("fire"); t["news"].append("Fire took a row of houses.")
        d["accident"] += round(n0 * .002 * rng.random())
        worry(t, "order", rng)
    if rng.random() < .10:
        topic = rng.choice(("learning", "craft"))
        t["news"].append("Parents ask who will teach the children." if topic == "learning" else "The workshops complain of worn tools and slow work.")
        worry(t, topic, rng)
    if s["craft"] - old["skills"]["craft"] > .012:  # machines frighten the people whose work they do
        g = t["groups"]["labourers"]; g["fear"] = clamp(g["fear"] + .06)
        t["news"].append("New tools stand in the workshops, and labourers ask who will still be needed.")
        t["worries"]["labourers"] = "order"
    bad = [x for x in ("famine", "epidemic", "raid") if x in t["events"]]
    # in loop.py (towns with "life") the people remember bad years themselves, and whom to blame is their own choice
    if wary and bad and (t["followed"] or old["followed"]) and "life" not in old and "minds" not in old:  # bad luck soon after doing as the voice said
        for g in t["groups"].values(): g["fear"] = clamp(g["fear"] + .05 * len(bad) * g["nerves"] * (1 - g["trust"]))
        t["news"].append(f"Some {max(t['groups'], key=lambda k: t['groups'][k]['fear'] - t['groups'][k]['trust'])} whisper that the voice brought this on the town.")
    t["moved"] = round(n0 * clamp(.006 * (s["craft"] - .25) + .004 * (s["order"] - .35) - .10 * hunger - .01 * t["unrest"] + ((.01 * (v["wealth"] - .2) - .03 * valley.crowded(t)) if v else 0), -.06, .02))
    if v: valley.year_end(t, fed)
    t["people"] = max(0, n0 + t["births"] - sum(d.values()) + t["moved"])
    t["graves"] += sum(d.values())
    if t["people"] < 100: t["people"] = 0; t["news"].append("The last families left. The town is empty.")
    if not t["news"]: t["news"] = ["A quiet year."]
    return t


def worry(t, topic, rng):
    """Two groups take the trouble to heart; those who already care about it most likely of all."""
    for g in sorted(GROUPS, key=lambda g: rng.random() - (topic in t["groups"][g]["cares"]))[:2]:
        t["worries"][g] = topic


def observe(t):
    """What someone standing in the town would see and hear. Never the numbers behind it."""
    def level(x, *words): return words[min(len(words) - 1, int(clamp(x) * len(words)))]
    out = [f"It is year {t['year'] + 1} since the voice was first heard. About {round(t['people'], -1)} people live here."]
    if t["year"]:
        total = sum(t["deaths"].values())
        worst = max(t["deaths"], key=t["deaths"].get)
        out.append(f"The parish book for last year lists {t['births']} births and {total} burials, most of them from {worst}."
                   + (f" {-t['moved']} people moved away." if t["moved"] < -5 else ""))
    out.append("Granaries: " + level(t["grain"] / 1.2, "empty", "low", "half full", "full") + ".")
    s = t["skills"]
    out.append("Fields: " + level(s["food"], "thin and badly kept", "fair", "well kept", "rich") + ". Lanes: "
               + level(s["cleanliness"], "foul", "swept now and then", "mostly clean", "clean") + ". The sick: "
               + level(s["medicine"], "left to prayer and old remedies", "given simple care", "nursed by trained people", "treated by skilled doctors") + ".")
    out.append("Children: " + level(s["learning"], "hardly any can read", "some can read", "most can read", "all are schooled") + ". Workshops: "
               + level(s["craft"], "everything is made by hand", "hand tools, horses and a water wheel", "good machines", "fine, exact machines") + ".")
    if "valley" in t: out.append(valley.look(t))
    if t["works"]: out.append("New things in use here: " + ", ".join(t["works"]) + ".")
    talk = {"food": "where next winter's bread will come from", "cleanliness": "the filth in the lanes", "medicine": "the sick and who will tend them",
            "defence": "raiders and the unguarded road", "order": "who decides things in this town", "learning": "the children", "craft": "work",
            "land": "where their children will live", "trade": "prices and the market"}
    for name, g in t["groups"].items():
        mood = g["fear"] - g["trust"]
        line = ("cross the street to avoid the square" if mood > .4 else "fall silent when you are mentioned" if mood > .15
                else "argue among themselves about you" if mood > -.15 else "stop to listen when you speak" if mood > -.45
                else "gather early to hear you")
        out.append(f"The {name} {line}." + (f" They keep talking about {talk[t['worries'][name]]}." if name in t["worries"] else ""))
    out.append("Last year: " + " ".join(t["news"]))
    return "\n".join(out)
