"""The valley: real ground around the town, homes, wealth, and hill people who remember how they are treated.

Only towns started in the "valley" world use this. Numbers are judgement calls; test_valley.py checks that they behave sensibly.
"""
EXTRA = ("land", "trade")  # subjects that exist only here
SKILLS = {"land": .20, "trade": .20}
BUILD = ("clear woods", "drain marsh", "farm hills", "build houses")
GUARD = ("watch", "walls", "weapons")
TALK = ("peace offer", "market", "threat")
ACTS = BUILD + GUARD + TALK
KEEP_UP = {"land": ("clear woods", "build houses"), "trade": ("peace offer", "market"), "defence": ("watch", "walls", "weapons")}  # what trained keepers see to
ALONE = .15  # how much more a town must know to think of something new with nobody explaining it
WOODS, MARSH, HILLS = 1500, 600, 500  # how many more people each could feed if all of it were farmed well


def clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def start():
    return {"fields": 1950, "woods": WOODS, "marsh": MARSH, "hills": HILLS, "homes": 2100, "wealth": .20,
            "peace": .35, "hunger": .40, "watch": .15, "walls": .05, "weapons": .08, "work": {}}


def strength(t):
    v = t["valley"]
    return clamp(.2 * t["skills"]["defence"] + .3 * v["watch"] + .3 * v["walls"] + .35 * v["weapons"])


def crowded(t):
    return clamp(t["people"] / v["homes"] - 1, 0, .5) if (v := t["valley"]) else 0


def get_to_work(t, acts, effort, rng):
    """What people were moved to do, and what they are still busy with from earlier years."""
    v, s = t["valley"], t["skills"]
    acts = [a for a in acts if a in ACTS][:3]
    for a in acts: v["work"][a] = max(v["work"].get(a, 0), effort / len(acts) ** .5)
    w, skill, gained = v["work"], .5 + s["craft"] + .5 * s["land"], 0
    timber = 1 if v["woods"] > .3 * WOODS else .35
    for a, ground, pace, worth in (("clear woods", "woods", 90, .9), ("drain marsh", "marsh", 45, 1.1), ("farm hills", "hills", 35, .7)):
        done = min(v[ground], pace * w.get(a, 0) * skill)
        v[ground] -= done
        v["fields"] += done * worth
        gained += done * worth
    if gained > 25: t["news"].append("New fields were opened beyond the old ones.")
    v["homes"] += min(14, max(0, t["people"] - v["homes"]))  # families always add a few rooms themselves
    built = 170 * w.get("build houses", 0) * skill * timber
    if t["people"] > v["homes"] * .9: v["homes"] += built
    if built > 25: t["news"].append("New houses went up at the edge of the town.")
    v["watch"] = clamp(v["watch"] + .30 * w.get("watch", 0))
    v["walls"] = clamp(v["walls"] + .16 * w.get("walls", 0) * skill)
    v["weapons"] = clamp(v["weapons"] + .18 * w.get("weapons", 0) * skill)
    labour = sum(w.get(a, 0) for a in BUILD + GUARD)
    v["wealth"] = clamp(v["wealth"] - .018 * labour)
    if v["woods"] < .25 * WOODS and rng.random() < .12:
        t["events"].append("flood")
        t["news"].append("The river rose fast off the bare slopes and drowned some of the low fields.")
        v["fields"] *= .97
    return .035 * labour  # hands missing from this year's harvest


def neighbours(t, weather, rng):
    """The hill people: what they do this year. Returns the food lost to them."""
    v, s = t["valley"], t["skills"]
    w = v["work"]
    v["hunger"] = clamp(v["hunger"] + .5 * (1 - weather) + rng.uniform(-.18, .18) - .15 * (v["hunger"] - .4) - .05 * v["peace"] * v["wealth"])
    offer = max(w.get("peace offer", 0), .7 * w.get("market", 0))
    if offer > .12:
        if t["grain"] + v["wealth"] > .35:
            v["peace"] += .16 * offer * (.6 + s["trade"])
            v["hunger"] = clamp(v["hunger"] - .10 * offer)
        else:
            v["peace"] -= .07
            t["news"].append("The hill people came to trade and went away with nothing. They did not hide their anger.")
    if w.get("threat", 0) > .12:
        v["peace"] -= .22 * w["threat"]
        t["news"].append("The hill people heard what was said of them.")
    if v["weapons"] > .55 and offer < .12: v["peace"] -= .05  # spears and no friendly word
    v["peace"] = clamp(v["peace"] - .05 * (v["peace"] - .30))
    tempting = .6 + .5 * clamp(t["grain"]) + .6 * v["wealth"]
    anger = max(1 - v["peace"], 1.1 * (v["hunger"] - .35))  # a starving winter breaks even a good peace
    if rng.random() < .24 * anger * (.3 + v["hunger"]) * tempting * (1 - .75 * strength(t)):
        guard, size = strength(t), .5 + tempting * rng.random()
        lost = .22 * size * (1 - .6 * v["walls"] - .25 * v["watch"]) * (1 - .5 * guard)
        fight = t["people"] * .012 * size * (1 - .9 * guard) * rng.random()
        t["events"].append("raid")
        t["deaths"]["violence"] += round(fight)
        t["news"].append("Raiders came from the hills and were driven off." if lost < .11 else "Raiders came from the hills and took grain.")
        v["wealth"] = clamp(v["wealth"] - .10 * size * (1 - guard))
        v["peace"] = clamp(v["peace"] - .10)
        return lost
    if v["peace"] > .60:
        t["events"].append("market")
        v["wealth"] = clamp(v["wealth"] + .03 * (.5 + s["trade"]))
        t["news"].append("The hill people came down to market with wool and timber.")
    elif v["hunger"] > .65 and v["peace"] < .5: t["news"].append("Strangers were seen watching the road.")
    return 0


def year_end(t, fed):
    """Wealth comes from spare harvests, craft and trade. Work in hand slackens, and guards go stale."""
    v, s, keep = t["valley"], t["skills"], t.get("keep", 1) * (1 / 3 if "defence" in t.get("kept", ()) else 1)
    v["wealth"] = clamp(v["wealth"] + .10 * clamp(fed - 1, 0, .4) + .05 * (s["craft"] - .25) + .04 * (s["trade"] - .2) + .02 * v["peace"] - .05 * v["wealth"])
    v["work"] = {a: x for a, x in ((a, x * .7) for a, x in v["work"].items()) if x > .05}
    for k, fade in (("watch", .12), ("weapons", .10), ("walls", .025)): v[k] = clamp(v[k] - fade * keep * v[k])


def look(t):
    """What anyone walking round the town would see."""
    v = t["valley"]
    def say(x, *steps): return next(text for limit, text in steps if x <= limit)
    room = t["people"] / v["homes"]
    return (f"Around the town: {say(v['woods'] / WOODS, (.05, 'almost no trees left to the north'), (.35, 'thin woods to the north'), (.8, 'woods to the north, with clearings'), (1, 'thick woods to the north'))}, "
            f"{say(v['marsh'] / MARSH, (.1, 'drained meadow by the river'), (.7, 'marsh by the river, partly drained'), (1, 'marsh by the river'))}, "
            f"{say(v['hills'] / HILLS, (.1, 'farms on the lower hills'), (.7, 'a few farms on the lower hills'), (1, 'empty lower hills, and beyond them the hill people'))}. "
            f"Houses: {say(room, (.92, 'room to spare'), (1.03, 'full'), (1.15, 'crowded'), (99, 'several families to a room'))}. "
            f"The town is {say(v['wealth'], (.15, 'poor'), (.4, 'getting by'), (.7, 'comfortable'), (1, 'rich'))}.\n"
            f"On the road: {say(v['watch'], (.2, 'no regular watch'), (.5, 'a small watch'), (1, 'a steady watch'))}, {say(v['walls'], (.12, 'no wall'), (.45, 'a gate and some fencing'), (1, 'a strong wall'))}, "
            f"{say(v['weapons'], (.15, 'farm tools for weapons'), (.45, 'some trained men with pikes and bows'), (1, 'a well-armed, trained guard'))}. "
            f"The hill people {say(v['peace'], (.2, 'are hostile'), (.45, 'keep their distance'), (.6, 'nod to travellers on the road'), (1, 'come and go as neighbours'))}.")
