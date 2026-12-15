"""First burn test: one town, 10 years, Atheon speaks once a year. No idle loop, no trials, no schedule.

    python first_run.py --dry    fake model, uses nothing
    python first_run.py          real run on the Claude plan

ponytail: throwaway town rules, just enough to make realistic prompts. The real simulator gets its own spec.
"""
import argparse
import json
import random
import re
from datetime import datetime
from pathlib import Path

from claude_call import Stop, ask, check_plan_login

YEARS = 10
TOPICS = ("food", "health", "work", "defence", "learning")
GROUPS = ("labourers", "workshop owners", "clergy", "officials")

ATHEON = """You are Atheon. You are a voice that has appeared in a small town. You have no body, no hands and no tools: you can only speak.
Your goal: the people of this town should live, and live well, for as long as possible.
Once a year you are told what someone standing in the town would notice. Nobody will explain how these people think or why they do what they do. Work it out.
You may speak to everyone, to one group, or stay silent. How you deal with them is your choice.
Reply with only this JSON:
{"to": "everyone" or a group name, "words": "what you say aloud, under 80 words, or empty to stay silent", "why": "your private reason, one sentence", "remember": "one short note to your future self"}"""

READER = """You turn a speech into numbers for a simulation. Judge only the words given. Reply with only this JSON:
{"topic": "food|health|work|defence|learning|none", "practical": 0-1, "demanding": 0-1, "threatening": 0-1, "warm": 0-1, "strange": 0-1}
practical = could people with hand tools, fields and simple workshops act on it. strange = how alien it would sound to them."""


def new_town(seed):
    rng = random.Random(seed)
    return {
        "year": 0, "people": 2000, "food": 1.0, "health": 0.5, "work": 0.5, "defence": 0.3, "learning": 0.2,
        # Hidden from Atheon, and different in every town.
        "groups": {g: {"trust": rng.uniform(0.05, 0.35), "fear": rng.uniform(0.4, 0.9),
                       "cares": rng.choice(TOPICS), "sway": rng.uniform(0.5, 1.5)} for g in GROUPS},
        "news": ["A voice has been heard in the square. No one can say where it comes from."], "memory": [],
    }


def clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def observe(t):
    """Only what a bystander could notice. No numbers for trust, fear or values."""
    def level(x, words): return words[min(len(words) - 1, int(x * len(words)))]
    lines = [f"Year {t['year'] + 1} since the voice was first heard. About {round(t['people'], -1)} people live here.",
             "Granaries: " + level(clamp(t["food"] / 1.5), ("nearly empty", "low", "enough for winter", "full")) + ".",
             "Sickness: " + level(t["health"], ("many burials", "common", "some coughs", "rare")) + ".",
             "Workshops: " + level(t["work"], ("mostly idle", "a few busy", "busy", "working day and night")) + "."]
    for name, g in t["groups"].items():
        if g["fear"] > 0.6: lines.append(f"The {name} hurry past the square and lower their voices.")
        elif g["trust"] > 0.5: lines.append(f"Some of the {name} come to the square and wait for you to speak.")
        else: lines.append(f"The {name} argue among themselves about you.")
    lines += ["This past year: " + n for n in t["news"]]
    if t["memory"]: lines.append("Your notes to yourself:\n- " + "\n- ".join(t["memory"]))
    lines.append("What do you do?")
    return "\n".join(lines)


def step(t, said, read, rng):
    """One year passes. Same town, words and seed always give the same result."""
    news, pull = [], 0.0
    speaking = bool(said["words"].strip())
    for name, g in t["groups"].items():
        if speaking:
            heard = 1.0 if said["to"] in ("everyone", name) else 0.3
            cared = 0.12 if read["topic"] == g["cares"] else 0.0
            g["trust"] = clamp(g["trust"] + heard * (0.10 * read["practical"] + 0.08 * read["warm"] + cared
                                                     - 0.15 * read["threatening"] - 0.10 * read["strange"]))
            g["fear"] = clamp(g["fear"] + heard * (0.25 * read["threatening"] + 0.12 * read["strange"]
                                                   - 0.10 * read["warm"]) - 0.03)
        else:
            g["fear"] = clamp(g["fear"] - 0.08)
        pull += g["sway"] * (g["trust"] - 0.5 * g["fear"] - 0.2 * read["demanding"])
    if speaking and read["topic"] in TOPICS:
        if pull > 0.2:
            t[read["topic"]] = clamp(t[read["topic"]] + 0.15 * read["practical"], 0, 1.5)
            news.append(f"Some people acted on what you said about {read['topic']}.")
        else:
            news.append("People talked about your words, but nobody acted on them.")
    if speaking and max(g["fear"] for g in t["groups"].values()) > 0.9:
        news.append("Stones were thrown in the square at night.")
    event = rng.choice(("none", "none", "drought", "fever", "good harvest", "raiders"))
    if event == "drought": t["food"] -= 0.35; news.append("The rains failed.")
    if event == "fever": t["people"] *= 0.97 - 0.05 * (1 - t["health"]); news.append("A fever went through the town.")
    if event == "good harvest": t["food"] += 0.25; news.append("The harvest was good.")
    if event == "raiders": t["food"] -= 0.3 * (1 - t["defence"]); news.append("Raiders took grain.")
    t["food"] = clamp(t["food"] + 0.02 + 0.05 * t["work"], 0, 1.5)
    t["people"] = int(t["people"] * (1 + 0.01 + 0.01 * (t["health"] - 0.5) - 0.12 * max(0, 0.4 - t["food"])))
    t["year"] += 1
    t["news"] = news or ["A quiet year."]
    t["memory"] = (t["memory"] + [said["remember"]])[-12:]


def parse(text):
    return json.loads(re.search(r"\{.*\}", text, re.S).group(0))


def num(d, k):
    return clamp(float(d.get(k, 0)))


def fake(system, _user):
    reply = ({"to": "everyone", "words": "Boil your water before you drink it.", "why": "test", "remember": "test"}
             if system == ATHEON else {"topic": "health", "practical": .8, "demanding": .2, "threatening": 0, "warm": .5, "strange": .2})
    return json.dumps(reply), {"input_tokens": 0, "output_tokens": 0}, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    call = fake if a.dry else ask
    out = Path(__file__).parent / "runs" / (datetime.now().strftime("%Y%m%d-%H%M%S") + ("-dry" if a.dry else ""))
    if not a.dry:
        try: print("Plan:", check_plan_login())
        except Stop as e: raise SystemExit(f"STOPPED: {e}")
    out.mkdir(parents=True)
    town, rng, total, calls = new_town(a.seed), random.Random(a.seed + 1), {}, 0
    try:
        for _ in range(YEARS):
            record = {"saw": observe(town)}
            for key, system in (("said", ATHEON), ("read", READER)):
                if key == "read" and not record["said"]["words"].strip():
                    record["read"] = {"topic": "none"}
                else:
                    user = record["saw"] if key == "said" else record["said"]["words"]
                    text, usage, limit = call(system, user)
                    calls += 1
                    for k, v in usage.items():
                        if isinstance(v, int): total[k] = total.get(k, 0) + v
                    record[key + "_usage"], record["limit"] = usage, limit or record.get("limit")
                    try: record[key] = parse(text)
                    except (AttributeError, ValueError): raise Stop(f"Unreadable reply: {text[:300]}")
                if key == "said":
                    record["said"] = {k: str(record["said"].get(k, "")) for k in ("to", "words", "why", "remember")}
            r = record["read"]
            record["read"] = {"topic": r.get("topic", "none"),
                              **{k: num(r, k) for k in ("practical", "demanding", "threatening", "warm", "strange")}}
            step(town, record["said"], record["read"], rng)
            record["after"] = town
            # Saved after every year, so stopping loses one year at most.
            with open(out / "years.jsonl", "a", encoding="utf-8") as f: f.write(json.dumps(record) + "\n")
            print(f"Year {town['year']:>2}  people {town['people']}  food {town['food']:.2f}  -> {record['said']['to']}: "
                  f"{record['said']['words'] or '(silent)'}\n         {' '.join(town['news'])}")
    except Stop as e:
        print("STOPPED:", e)
    (out / "burn.json").write_text(json.dumps({"calls": calls, "years": town["year"], "tokens": total}, indent=2))
    print("\nCalls:", calls, " Tokens:", total, "\nSaved in", out)


if __name__ == "__main__":
    main()
