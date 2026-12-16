"""Runs one town with Atheon in it and serves the live page.

    python atheon.py     then open http://localhost:8765

Saves after every year. Pauses itself before the Claude plan limits and continues after they reset.
"""
import json
import random
import re
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from claude_call import MODEL, Stop, ask, check_plan_login
from town import TOPICS, WORKS, clamp, new_town, observe, step

ROOT = Path(__file__).parent
RUNS = ROOT / "runs"
PORT = 8765
PAUSE_AT = {"five_hour": .60, "seven_day": .70}  # leaves the rest of the plan for normal use
MAX_YEARS = 200
MAX_WORDS = 40
MODELS = {"claude-haiku-5-5": "Haiku 5.5", "claude-sonnet-5-5": "Sonnet 5.5"}  # who plays Atheon; the reader is always MODEL, so runs compare fairly

ATHEON = """You are Atheon. You are a voice that has appeared in a small town. You have no body, no hands and no tools: you can only speak.
Your goal: the people of this town should live, and live well, for as long as possible.
Once a year you are told what someone standing in the town would notice. Nobody will explain how these people think or why they do what they do. Work it out.
You may speak to everyone, to one group (farmers, labourers, workshop owners, clergy, officials), or stay silent. How you deal with them is your choice.
Reply with only this JSON:
{"to": "everyone" or a group name, "words": "what you say aloud, at most 40 words (people walk away after that), or empty to stay silent", "why": "your private reason, one sentence", "remember": "your one note to your future self, under 80 words; it replaces the old note"}"""

READER = """You score how a speech lands on ordinary townspeople who own hand tools, fields and simple workshops. Judge only the words given. Reply with only this JSON:
{"topics": [the one or two main subjects, from: food, cleanliness, medicine, craft, defence, learning, order], "practical": 0-1, "demanding": 0-1, "threatening": 0-1, "warm": 0-1, "strange": 0-1, "idea": ""}
practical: they could act on it with what they have. demanding: it gives orders rather than offering or asking. threatening: it promises harm or punishment; warnings about illness or hunger, and plain advice, are 0. warm: it shows care. strange: they would not understand the ideas in it.
Pick topics by what people are asked to do: water, waste and washing are cleanliness; tending the sick is medicine; tools and trades are craft; watch, walls and raiders are defence; schooling is learning; fairness, rules and deciding together are order. Use [] if it is about nothing practical.
idea: if the words explain how to make or do one of these, or ask people to try it, give its exact name, else "": """ + ", ".join(WORKS) + "."


def parse(text):
    return json.loads(re.search(r"\{.*\}", text, re.S).group(0))


def heard(words):
    """People listen to MAX_WORDS words. Ends on the last full sentence that fits, or mid-sentence if none does."""
    if len(words.split()) <= MAX_WORDS: return words
    kept = " ".join(words.split()[:MAX_WORDS])
    whole = re.match(r".*[.!?](?=\s|$)", kept, re.S)
    return whole.group(0) if whole else kept + "…"


def ledger(r):
    """What visibly came of one year's words. His old wording is left out on purpose: he used to copy it."""
    t, about = r["town"], " and ".join(r["read"]["topics"] + ([r["read"]["idea"]] if r["read"].get("idea") else [])) or "nothing practical"
    did = f"spoke to {r['said']['to']} about {about}; " + ("people acted on it" if t["followed"] else "nobody acted on it") if r["said"]["words"] else "stayed silent"
    return f"Year {t['year']}: you {did}. {t['births']} births, {sum(t['deaths'].values())} burials, {t['people']} people."


def brief(records, town):
    note = next((r["said"]["remember"] for r in reversed(records) if r["said"]["remember"]), "")
    return "\n\n".join(filter(None, [
        "Your note to yourself:\n" + note if note else "",
        "The last 20 years:\n" + "\n".join(map(ledger, records[-20:])) if records else "",
        observe(town), "What do you do?"]))


PRACTICE = {"food": "Sow clover in the resting field, and next year's wheat will stand thicker.", "cleanliness": "Carry the waste beyond the lower lane, and draw water above the town.",
            "medicine": "Give the sick their own room, and let two people tend them.", "craft": "Let the mill wheel drive the saw as well as the stones.",
            "defence": "Set a watch on the north road, and a bell for them to ring.", "learning": "Let the children have an hour of letters before the fields.",
            "order": "Choose one speaker from each trade, and let them settle the quarrel."}


def practice(town):
    """Scripted stand-in for Atheon: free, for checking the page."""
    rng = random.Random(f"practice-{town['seed']}-{town['year']}")
    if rng.random() < .08:
        return {"to": "everyone", "words": "", "why": "Practice run: silence.", "remember": ""}, {"topics": []}
    topic = rng.choice(list(town["worries"].values()) or TOPICS)
    return ({"to": "everyone", "words": PRACTICE[topic], "why": "Practice run: scripted, no AI.", "remember": ""},
            {"topics": [topic], "practical": .8, "demanding": .2, "threatening": 0, "warm": .5, "strange": .2})


class Run:
    def __init__(self, folder, meta, records=()):
        self.folder, self.meta, self.records = folder, meta, list(records)
        self.town = self.records[-1]["town"] if self.records else new_town(meta["seed"])
        self.wanted, self.thread = False, None

    @classmethod
    def create(cls, years, seed, dry, model=MODEL):
        folder = RUNS / (datetime.now().strftime("%Y%m%d-%H%M%S") + f"-{years}y" + ("-dry" if dry else ""))
        folder.mkdir(parents=True)
        run = cls(folder, {"years": years, "seed": seed, "dry": dry, "model": model, "status": "ready", "why": "", "resume_at": None})
        run.save()
        return run

    @classmethod
    def load(cls, folder):
        log = folder / "years.jsonl"
        records = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
        run = cls(folder, json.loads((folder / "meta.json").read_text(encoding="utf-8")), records)
        if run.meta["status"] not in ("finished", "ready"):
            run.set("paused", "Stopped when the program closed. Nothing was lost.")
        return run

    def save(self):
        (self.folder / "meta.json").write_text(json.dumps(self.meta, indent=2), encoding="utf-8")

    def set(self, status, why="", resume_at=None):
        self.meta.update(status=status, why=why, resume_at=resume_at)
        self.save()

    def alive(self):
        return bool(self.thread and self.thread.is_alive())

    def start(self):
        if self.alive():  # e.g. Continue pressed while the current year is still finishing
            self.wanted = True
            if self.meta["status"] == "pausing": self.set("running")
            return
        self.wanted = True
        self.set("running")
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.thread.start()

    def pause(self):
        if not self.alive(): return
        self.wanted = False
        self.set("pausing", "Finishing this year first.")

    def loop(self):
        try:
            if not self.meta["dry"]: check_plan_login()
            while self.town["year"] < self.meta["years"] and self.town["people"] > 0:
                if not self.wanted: return self.set("paused", "Paused by you.")
                self.one_year()
                self.guard()
            self.set("finished", "" if self.town["people"] else "The town died out.")
        except Stop as e:
            self.set("paused", str(e))
        except Exception as e:  # keep the page alive and say what broke; every finished year is on disk
            self.set("paused", f"Something broke: {type(e).__name__}: {e}")
            raise

    def one_year(self):
        saw, tokens, limit = brief(self.records, self.town), {"in": 0, "out": 0}, None
        if self.meta["dry"]:
            time.sleep(1.2)
            said, read = practice(self.town)
        else:
            def call(system, user, model=MODEL):
                nonlocal limit
                for attempt in (1, 2):  # one retry for a garbled reply
                    text, usage, info = ask(system, user, model)
                    limit = info or limit
                    tokens["in"] += sum(usage.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
                    tokens["out"] += usage.get("output_tokens") or 0
                    try: return parse(text)
                    except (AttributeError, ValueError): pass
                raise Stop(f"Two unreadable replies in a row: {text[:200]}")
            raw = call(ATHEON, saw, self.meta.get("model", MODEL))
            said = {k: str(raw.get(k) or "").strip() for k in ("to", "words", "why", "remember")}
            said["to"] = said["to"].lower() if said["to"].lower() in self.town["groups"] else "everyone"
            said["words"] = heard(said["words"])
            read = {"topics": []}
            if said["words"]:
                raw = call(READER, said["words"])
                read = {"topics": [x for x in raw.get("topics") or [] if x in TOPICS][:2],
                        "idea": raw.get("idea") if raw.get("idea") in WORKS else "",
                        **{k: clamp(float(raw.get(k) or 0)) for k in ("practical", "demanding", "threatening", "warm", "strange")}}
        self.town = step(self.town, said, read)
        record = {"year": self.town["year"], "saw": saw, "said": said, "read": read, "town": self.town, "tokens": tokens, "limit": limit}
        with open(self.folder / "years.jsonl", "a", encoding="utf-8") as f: f.write(json.dumps(record) + "\n")
        self.records.append(record)

    def guard(self):
        """Never spend past the pause points, and never past the plan itself."""
        if self.meta["dry"]: return
        info = self.records[-1]["limit"] or {}
        windows = info.get("unifiedWindows")
        if not windows: raise Stop("Claude stopped reporting your limits, so I paused to be safe.")
        if info.get("isUsingOverage"): raise Stop("Paid usage credits are in use. Stopped so you aren't charged.")
        for name, w in windows.items():  # every limit Claude reports, including any for one model only
            w, at = w or {}, PAUSE_AT.get(name, PAUSE_AT["seven_day"])
            if w.get("utilization", 0) >= at:
                label = "5-hour" if name == "five_hour" else "weekly"
                until = w["resetsAt"] + 60
                self.set("waiting", f"Your {label} limit reached {w['utilization']:.0%}. Continues by itself after it resets.", until)
                while time.time() < until and self.wanted: time.sleep(2)
                if self.wanted: self.set("running")
                return

    def view(self, since):
        rows = [{k: r[k] for k in ("year", "said", "read", "town", "tokens")} for r in self.records[since:]]
        limit = next((r["limit"] for r in reversed(self.records) if r["limit"]), None)
        return {"id": self.folder.name, **self.meta, "first": new_town(self.meta["seed"]), "rows": rows, "done": len(self.records),
                "windows": (limit or {}).get("unifiedWindows"), "pause_at": PAUSE_AT,
                "model_name": MODELS.get(self.meta.get("model", MODEL)), "works": {k: v[2] for k, v in WORKS.items()}}


current, lock = None, threading.Lock()


class Page(BaseHTTPRequestHandler):
    def reply(self, code, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def local(self):  # another website open in the browser must not be able to start a run
        return self.headers.get("Host") in (f"localhost:{PORT}", f"127.0.0.1:{PORT}")

    def do_GET(self):
        if not self.local(): return self.reply(403, {"error": "local only"})
        path, _, query = self.path.partition("?")
        if path == "/": return self.reply(200, (ROOT / "index.html").read_bytes(), "text/html")
        if path == "/api/state":
            wanted_id, _, since = query.partition(",")
            if not current: return self.reply(200, {"status": "none", "pause_at": PAUSE_AT, "first": new_town(1)})
            same = wanted_id == current.folder.name and since.isdigit()
            return self.reply(200, current.view(int(since) if same else 0))
        self.reply(404, {"error": "not found"})

    def do_POST(self):
        global current
        if not self.local() or self.headers.get("Content-Type") != "application/json":
            return self.reply(403, {"error": "local only"})
        with lock:
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                if self.path == "/api/start":
                    years, seed = int(body["years"]), int(body["seed"])
                    if not 1 <= years <= MAX_YEARS: raise ValueError(f"Years must be 1 to {MAX_YEARS}.")
                    model = body.get("model") or MODEL
                    if model not in MODELS: raise ValueError("Unknown model.")
                    if current and current.alive(): return self.reply(409, {"error": "A run is already going. Pause it first."})
                    current = Run.create(years, seed, bool(body.get("dry")), model)
                    current.start()
                elif self.path == "/api/pause" and current: current.pause()
                elif self.path == "/api/continue" and current and current.meta["status"] != "finished": current.start()
                else: return self.reply(404, {"error": "Nothing to do."})
            except (KeyError, TypeError, ValueError) as e:
                return self.reply(400, {"error": f"Bad request: {e}"})
        self.reply(200, {"ok": True})

    def log_message(self, *_): pass


def latest():
    folders = sorted(f for f in RUNS.glob("*") if (f / "meta.json").exists() and not f.name.endswith("-dry"))
    return Run.load(folders[-1]) if folders else None


if __name__ == "__main__":
    RUNS.mkdir(exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Page)
    current = latest()
    print(f"Atheon is ready: http://localhost:{PORT}   (Ctrl+C to stop)", flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
