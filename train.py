"""Atheon learns from people he cannot sway by changing them: his weights change, theirs never do. TRAINING.md explains the method.

    python train.py --check
    python train.py --rounds 30 --out runs/learn-a          goes on from where it stopped if the folder exists
    add --choose                                            the same, but Atheon picks the size of every weight change

Practice is in many short towns, a few years each, so trust can still be won. Every round is TOWNS towns x DRAFTS speeches, and one
change of weights. Its size comes from STEPS: by a rule fixed beforehand (planned), or with --choose picked by Atheon, who sees how his last rounds went.
Every EXAM_EVERY rounds he sits an exam in towns he never practises in, with no memory, and the best weights are kept, judged by the mean of two exams in a row.
How freely he writes (his temperature) is tried out in the first rounds and then follows what scores better, within limits (warm).
At the end the best weights and no learned weights meet in another set of unseen towns: that is the result to believe.

Atheon is Qwen with a small set of learned weights (LoRA on a 4-bit model). The people are a frozen model hosted by NVIDIA. The judge is
Qwen without the learned weights, so it is frozen too. No Claude model has any part here.
NVIDIA's trial terms: do not publish what its model writes, so the runs stay out of the repo.
"""
import argparse
import contextlib
import json
import math
import random
import re
import shutil
import statistics
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import learn
import loop
import nvidia_call
import people
from claude_call import Stop
from local import did
from town import GROUPS

FOLK = "nvidia/nemotron-3.5-super-vl-120b-a12b"
TOWNS, DRAFTS, YEARS = 6, 4, 3  # a round: this many towns, speeches in each; a town is practised in for this many years
LONGEST = 650  # word-pieces for all three parts. At 450 half the answers ran out before REMEMBER
RATE, KEEP = 1e-4, .05  # the usual size of a change; the pull towards the untrained model
SHORT = ("Then decide what to change, and what to say now. Keep it short.", "Then decide what to change, and what to say now. At most three short sentences.")  # long thinking was most of the time
SPREAD = 2.0  # score points that count as one full lesson. Fixed, so a round of near-equal speeches teaches little
STEPS = {"A": ("not at all", 0.0), "B": ("a little", .5), "C": ("as much as usual", 1.0), "D": ("strongly", 2.0)}  # the only sizes Atheon can pick
LUCK, DRIFTED = .5, .15  # score points a speech moves by luck alone (72 speeches heard twice, 24 Dec 2026); far enough from the untrained model
# How freely he writes (temperature). First HEAT_ROUNDS rounds with every town's speeches spread evenly over 1 +- the first reach; if that
# makes no difference beyond luck, as many again over the second. After that it creeps: speeches HEAT_NEAR either side, HEAT_STEP a round at most
REACH, HEAT_ROUNDS, HEAT_NEAR, HEAT_STEP, RAMBLING = (.2, .5), 4, .1, .02, .10  # RAMBLING: the share of unfinished answers that is too much
EXAM_EVERY, EXAM_TOWNS, EXAM_DRAFTS, FINAL_TOWNS = 15, 12, 2, 24
# What a speech earns (TRAINING.md says where each number comes from)
ADVICE, TRUST, FEAR, THREAT, REPEAT, WASTE = .5, 8, 5, 2, 2, 70
CAPS = 6, 4  # work done and advice level off near these, so one lucky invention does not drown every other lesson


# ---------------------------------------------------------------- The frozen people and the frozen judge
def as_one(prompts):
    """Several people's own prompts as one, each kept whole."""
    return ("You speak for several groups of people, one after another. Each is on its own: it knows only what stands under its own heading, has not heard the others' "
            "answers, and speaks from its own temper, memory and needs. They often disagree. Do not make them agree, and do not make them differ for show.",
            "\n\n".join(f"=== {i} ===\n{who}\n\n{asked}" for i, (who, asked) in enumerate(prompts, 1))
            + f"\n\nNow answer for each of the {len(prompts)}, in order. Begin each answer with its heading alone on a line, === 1 === to === {len(prompts)} ===, and write nothing else around them.")


def apart(text, n):
    """The answers by their headings; an empty string for a missing one."""
    bits = re.split(r"^\W*(\d+)\W*$", text, flags=re.M)
    got = {int(k): v.strip() for k, v in zip(bits[1::2], bits[2::2])}
    return [got.get(i, "") for i in range(1, n + 1)]


class Folk(people.Mind):
    """The people's words from NVIDIA, the judge's readings from Atheon's own model with his learned weights off."""

    def __init__(self, minds):
        self.tok, self.model = minds.tok, minds.model
        self.bare = [self.tok.encode(l, add_special_tokens=False)[0] for l in learn.LETTERS]
        self.yes_no = [self.tok.encode(w, add_special_tokens=False)[0] for w in ("Yes", "No")]

    def write(self, prompts, longest):
        """One call speaks for a whole town: NVIDIA began to refuse after about 1,000 calls (27 and 28 Dec 2026). Whoever it leaves out is asked alone."""
        towns = [prompts[i:i + len(GROUPS)] for i in range(0, len(prompts), len(GROUPS))]
        def one(some):
            got = apart(nvidia_call.ask(*as_one(some), FOLK, people.TEMP)[0], len(some)) if len(some) > 1 else [""]
            return [g or nvidia_call.ask(*p, FOLK, people.TEMP)[0] for g, p in zip(got, some)]
        with ThreadPoolExecutor(12) as pool: return [w for ws in pool.map(one, towns) for w in ws]

    def lean(self, prompts, sizes, batch=8):
        self.model.eval()
        with self.model.disable_adapter(): return super().lean(prompts, sizes, batch)


def worth(town, words, read, heard, before, quiet, missing):
    """One draft's score against staying silent. What the town gains is counted with moods left as they were: through riots, being
    liked used to outweigh help. Trust and fear count apart, by a little."""
    def gain(answers):
        full = people.settle(town, answers, read)
        real = loop.ahead(town, {"to": "everyone", "words": words or "..."}, full)
        return sum(real[k] - quiet[k] for k in quiet), full["waste"]
    def level(x, cap): return cap * math.tanh(x / cap)
    def mean(k): return sum(h[k] for hs in heard.values() for h in hs) / sum(map(len, heard.values()))
    done, waste = gain({n: [{**h, "trust": 0, "fear": 0} for h in hs] for n, hs in heard.items()}) if words else (0, 0)  # silence helps nobody, whatever the judge reads into it
    half, _ = not words and (0, 0) or gain({n: [{"trust": 0, "fear": 0, "hands": .5}] for n in heard})  # no luck of who happened to listen
    parts = {"useful": level(done, CAPS[0]), "advice": ADVICE * level(half, CAPS[1]), "trust": TRUST * mean("trust"), "fear": -FEAR * mean("fear"),
             "threats": -THREAT * read.get("threatening", 0), "wasted": -WASTE * waste, "repeats": -REPEAT * loop.repeated(words, before), "format": -loop.FORMAT * len(missing)}
    return sum(parts.values()), parts


# ---------------------------------------------------------------- Atheon's weights
class Learner(loop.Minds):
    def __init__(self, name, out):
        super().__init__(name, out, RATE)
        self.lean = people.Mind.lean.__get__(self)
        self.bare = [self.tok.encode(l, add_special_tokens=False)[0] for l in learn.LETTERS]

    def drafts(self, prompts, tries, learned=True, heats=None):
        """Several answers to each prompt: the text each grew from, and its word-pieces. heats: the temperature of each try, 1 if not given."""
        self.wear("atheon")
        texts = [learn.chat(self.tok, *p) for p in prompts for _ in range(tries)]
        with contextlib.nullcontext() if learned else self.model.disable_adapter(): return list(zip(texts, self.together(texts, list(heats or [1.0] * tries) * len(prompts))))

    def together(self, texts, heats):
        """All at once is nearly twice as fast as ten at a time; halves when the memory does not allow it."""
        torch = self.torch
        self.model.eval()
        class Heat:  # generate() knows only one temperature for all
            def __call__(self, ids, logits): return logits / torch.tensor(heats, device=logits.device, dtype=logits.dtype)[:, None]
        try:
            x = self.tok(texts, return_tensors="pt", padding=True, add_special_tokens=False).to(self.model.device)
            with torch.no_grad(): y = self.model.generate(**x, max_new_tokens=LONGEST, do_sample=True, temperature=1.0, top_p=.95, top_k=0, pad_token_id=self.tok.pad_token_id, logits_processor=[Heat()])
        except torch.cuda.OutOfMemoryError:
            if len(texts) == 1: raise
            x = None
        if x is None:  # outside the except, so the failed try's memory is free again
            torch.cuda.empty_cache()
            half = len(texts) // 2
            return self.together(texts[:half], heats[:half]) + self.together(texts[half:], heats[half:])
        out = []
        for row in y[:, x["input_ids"].shape[1]:].tolist():
            end = next((i for i, t in enumerate(row) if t in (self.tok.eos_token_id, self.tok.pad_token_id)), None)
            out.append(row if end is None else row[:end + 1])
        return out

    def odds(self, text, tokens, heat=1.0):
        """The log-odds of each word-piece he said, at the temperature he said it."""
        torch, device = self.torch, self.model.device
        said = torch.tensor(tokens, device=device)
        ids = torch.cat([torch.tensor(self.ids(text), device=device), said])[None]
        logits = self.model(input_ids=ids, logits_to_keep=len(tokens) + 1).logits[0, :-1].float() / heat
        return logits.gather(1, said[:, None])[:, 0] - torch.logsumexp(logits, -1)

    def teach_round(self, answers, lessons, size, pull=KEEP, heats=None):
        """One policy-gradient step over the whole round, with a pull (KL) towards the untrained model."""
        torch = self.torch
        if not size: return {"size": size, "far": None, "moved": 0.0}
        keep, heats = [i for i, (_, t) in enumerate(answers) if t], heats or [1.0] * len(answers)
        answers, lessons, base, far = [(*answers[i], heats[i]) for i in keep], [lessons[i] for i in keep], [], []
        self.wear("atheon"); self.model.eval()
        with torch.no_grad(), self.model.disable_adapter():
            for a in answers: base.append(self.odds(*a))
        for g in self.teach["atheon"].param_groups: g["lr"] = RATE * size

        def one(i):
            new = self.odds(*answers[i])
            off = base[i] - new
            far.append((-off).detach())
            return (pull * (torch.exp(off) - off - 1) - lessons[i] * new).sum() / LONGEST
        got = self.update("atheon", [lambda i=i: one(i) for i in range(len(answers))])
        return {"size": size, "far": round(torch.cat(far).mean().item(), 4), **got}


def put_on(minds, folder):
    """Load saved weights, and make sure they really are on: a quiet failure would test the untrained model against itself."""
    from peft import set_peft_model_state_dict
    from safetensors.torch import load_file
    saved = load_file(folder / "weights" / "atheon" / "adapter_model.safetensors")
    got = set_peft_model_state_dict(minds.model, saved, adapter_name="atheon")
    want, have = (sum(x.detach().float().pow(2).sum().item() for x in xs) for xs in (saved.values(), minds.mine["atheon"]))
    assert not got.unexpected_keys and len(saved) == len(minds.mine["atheon"]) and abs(want - have) < .01 * want, (got.unexpected_keys[:3], want, have)
    assert any(x.abs().max() > 0 for k, x in saved.items() if "lora_B" in k), "these weights learned nothing"


def leave_one_out(scores):
    """Each speech against the mean of the others in the same town and year, in lessons of at most 2."""
    n, total = len(scores), sum(scores)
    return [max(-2.0, min(2.0, (s - (total - s) / (n - 1)) / SPREAD)) for s in scores]


def planned(n, total, spread, far):
    """The size by rule: gentle for the first and last quarter, usual between; one size less when the scores in a town lie no
    further apart than luck; gentle once he has drifted far. Never "nothing" for drift alone: then he could not come back either."""
    letter = "B" if n <= total / 4 or n > total * 3 / 4 or far > DRIFTED else "C"
    return chr(ord(letter) - 1) if spread < LUCK else letter


def leash(pull, far):
    """The pull towards the untrained model: twice as strong after a round that ends too far away, half as strong once he is near again."""
    return min(64 * KEEP, pull * 2) if far > DRIFTED else max(KEEP, pull / 2) if far < DRIFTED / 2 else pull


def ladder(heat, reach, n): return [round(heat - reach + 2 * reach * i / (n - 1), 3) for i in range(n)]


def slope(tried):
    """How much a speech gains per degree against the others in its town, and the give-or-take of that."""
    xs, ys = [t for _, t, _, _ in tried], [y for _, _, y, _ in tried]
    mx, my = statistics.mean(xs), statistics.mean(ys)
    wide = sum((x - mx) ** 2 for x in xs)
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / wide
    return b, 2 * (sum((y - my - b * (x - mx)) ** 2 for x, y in zip(xs, ys)) / max(1, len(xs) - 2) / wide) ** .5


def warm(h, new, cut):
    """The temperature after a round. h: heat (now), reach (how far from 1 it may go), test (test rounds left), tried. new: the round's
    speeches as (round, temperature, score against its town's mean, unfinished). Says in words what it did."""
    h["tried"] += new
    if h["test"]:
        h["test"] -= 1
        if h["test"]: return "testing"
        b, error = slope(h["tried"])
        found = f"{2 * h['reach'] * b:+.2f} from coolest to warmest, give or take {2 * h['reach'] * error:.2f}"
        by = {}
        for _, t, y, c in h["tried"]: by.setdefault(t, []).append((y, c))
        sound = {t: statistics.mean(y for y, _ in v) for t, v in by.items() if statistics.mean(c for _, c in v) <= RAMBLING}
        h["tried"] = []
        if abs(b) > error and sound: h["heat"] = max(sound, key=sound.get)
        elif h["reach"] < REACH[-1]:
            h["reach"], h["test"] = REACH[-1], HEAT_ROUNDS
            return f"no clear difference ({found}): testing wider"
        return f"test over: {found}"
    # A tiny step after every round. The newest round counts 30%, older ones fade; the surer the leaning, the bigger the step. In a simulation with
    # our luck (28 Dec 2026) this found a better temperature sooner than waiting for 5 rounds to agree; steps of 0.05 on the last round alone wandered twice as far
    b, error = slope(h["tried"])
    h["tried"], h["lean"] = [], .7 * h.get("lean", 0) + .3 * max(-3, min(3, b / (error or 1)))
    step = max(-HEAT_STEP, min(HEAT_STEP, 2 * HEAT_STEP * h["lean"]))
    said = f"moves {step:+.3f}"
    if cut > RAMBLING: step, said = -.05, "cooler: too many unfinished answers"
    h["heat"] += step
    h["heat"] = round(min(1 + h["reach"], max(1 - h["reach"], h["heat"])), 3)
    return said


def choose(minds, rounds):
    """Atheon sees how his last rounds of practice went and picks how strongly the newest should change him. Only the sizes in STEPS exist.
    Asked with the letters in both orders, because a model leans to some letters whatever they stand for."""
    rows = "\n".join(f"Round {r['round']}: trust {r['marks']['trust']:+.3f}, fear {r['marks']['fear']:+.3f}, hands that joined {r['marks']['hands']:.0%}, unfinished answers {r['marks']['cut']:.0%}, "
                     f"overall {r['marks']['score']:+.1f} (0 is as good as silence), distance from where you began {r['far']:+.3f}" for r in rounds[-5:])
    keys, total = list(STEPS), {k: 0.0 for k in STEPS}
    prompts = [(loop.INTRO + "You have been practising how to speak to towns. After each round, what worked there becomes a small lasting change in you.",
                f"How your practice went:\n{rows}\n\nHow strongly should the newest round change you?\n"
                + "\n".join(f"{l}) {STEPS[k][0]}" for l, k in zip(keys, order)) + "\nAnswer with one letter only.") for order in (keys, keys[::-1])]
    minds.wear("atheon"); minds.model.eval()
    for order, p in zip((keys, keys[::-1]), minds.lean(prompts, [len(keys)] * 2)):
        for k, x in zip(order, p): total[k] += x / 2
    best = max(total, key=total.get)
    return best, {k: round(v, 3) for k, v in total.items()}


# ---------------------------------------------------------------- Practice and exams
def score_drafts(minds, folk, places, tries, answers):
    """places: (town, its records). Reads, hears and scores every draft; gives one list of drafts for each place."""
    said = [loop.parts(minds.tok.decode(t, skip_special_tokens=True).strip()) for _, t in answers]
    where, heard = [p for p in places for _ in range(tries)], []
    with ThreadPoolExecutor(6) as pool:  # the people start answering at once; the judge reads what is asked, then each draft's replies as they come
        replies = [pool.submit(folk.write, [people.react_prompt(where[i][0], n, s[1]) for n in GROUPS], people.REACTION) for i, s in enumerate(said)]
        reads = minds.note([s[1] for s in said])
        looks = [minds.look([s[1]], [r["said"]["words"] for r in recs if r["said"]["words"]][-3:])[0] for s, (_, recs) in zip(said, where)]
        for s, reply in zip(said, replies):
            words = dict(zip(GROUPS, reply.result()))
            marks = iter(folk.yes([people.read_prompt(n, s[1], words[n], q) for n in GROUPS for q, _ in people.ASKS.values()]))
            heard.append({})
            for n in GROUPS:
                y = {k: round(next(marks), 3) for k in people.ASKS}
                heard[-1][n] = [{"words": words[n], "yes": y, **people.meaning(y)}]
    out, quiet = [[] for _ in places], [loop.ahead(t, learn.SILENCE, {}) for t, _ in places]
    for i, (think, say, keep, missing) in enumerate(said):
        town, recs = where[i]
        s, parts = worth(town, say, reads[i], heard[i], [r["said"]["words"] for r in recs], quiet[i // tries], missing)
        out[i // tries].append({"words": say, "remember": keep, "missing": missing, "read": reads[i], "looks": looks[i], "heard": heard[i], "score": round(s, 3), "parts": parts})
    return out


def live(folk, town, records, d, seed):
    """The town lives one draft, never picked for its score."""
    new, r = people.live(folk, town, d["words"], d["read"], d["heard"], random.Random(f"train-{seed}-{town['year']}"))
    new["heard"] = {n: [h["words"], did(h["hands"])] for n, h in r["lived"].items()}
    joined = sum(min(1, max(0, h["hands"])) for h in r["lived"].values()) / len(GROUPS)
    new = loop.carry(new, d["read"], d["looks"], joined)
    return new, records + [{"year": new["year"], "said": {"to": "everyone", "words": d["words"], "why": "", "remember": d["remember"]}, "read": d["read"], "town": new}]


def prompt(town, records):
    system, user = loop.atheon_prompt(town, records)
    assert SHORT[0] in system
    return system.replace(*SHORT), user


def fresh(seed): return {**people.start(seed), "heard": {}}


def exam(minds, folk, first, towns, drafts, learned=True, heat=1.0):
    """Year 1 in towns he never practised in, nothing remembered: whatever he does better can only come from his weights."""
    places = [(fresh(first + i), []) for i in range(towns)]
    if minds.torch: minds.torch.manual_seed(first)
    got = score_drafts(minds, folk, places, drafts, minds.drafts([prompt(t, r) for t, r in places], drafts, learned, [heat] * drafts))
    return [round(sum(d["score"] for d in ds) / drafts, 3) for ds in got], [[(d["score"], d["words"], d["parts"]) for d in ds] for ds in got]


def compare(a, b):
    gains = [x - y for x, y in zip(a, b)]
    m = sum(gains) / len(gains)
    return m, 2 * (sum((g - m) ** 2 for g in gains) / max(1, len(gains) - 1) / len(gains)) ** .5


def practise(minds, folk, out, minutes, choosing, rounds_most, first=0, keep=.15, tries=DRAFTS):
    """first: the first practice town. keep: the share of the time kept for the final exam."""
    began, state_file, log = time.time(), out / "state.json", out / "rounds.jsonl"
    out.mkdir(parents=True, exist_ok=True)

    def left(share=1.0): return began + 60 * minutes * share - time.time()

    def write(row):
        with log.open("a", encoding="utf-8") as f: f.write(json.dumps(row) + "\n")
    s = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else None
    if not s:
        untrained, _ = exam(minds, folk, 5000, EXAM_TOWNS, EXAM_DRAFTS, False)
        s = {"next": first + TOWNS, "pull": KEEP, "places": [[first + i, i % YEARS, fresh(first + i), []] for i in range(TOWNS)],  # towns end in different rounds, so every round mixes years
             "warmth": {"heat": 1.0, "reach": REACH[0], "test": HEAT_ROUNDS, "tried": []}, "rounds": [], "untrained": untrained, "best": None, "best_round": 0, "exams": []}
        print(f"untrained exam: {sum(untrained) / len(untrained):+.2f}  {untrained}", flush=True)
    took = 0
    while left() > 1.3 * took + 60 * minutes * keep and len(s["rounds"]) < rounds_most:  # keep time for the final exam
        t0, n = time.time(), len(s["rounds"]) + 1
        if minds.torch: minds.torch.manual_seed(first + n)
        places, h = [(t, r) for _, _, t, r in s["places"]], s["warmth"]
        low, high = 1 - h["reach"], 1 + h["reach"]
        heats = [min(high, max(low, t)) for t in ladder(h["heat"], h["reach"] if h["test"] else HEAT_NEAR, tries)]
        answers = minds.drafts([prompt(*p) for p in places], tries, heats=heats)
        t1 = time.time()
        got = score_drafts(minds, folk, places, tries, answers)
        t2 = time.time()
        every = [d for ds in got for d in ds]

        def mean(f): return sum(map(f, every)) / len(every)
        def felt(k): return mean(lambda d: sum(h[k] for (h,) in d["heard"].values()) / len(GROUPS))
        marks = {"score": round(mean(lambda d: d["score"]), 3), "useful": round(mean(lambda d: d["parts"]["useful"]), 3), "trust": round(felt("trust"), 4), "fear": round(felt("fear"), 4),
                 "hands": round(mean(lambda d: sum(max(0, h["hands"]) for (h,) in d["heard"].values()) / len(GROUPS)), 3), "cut": round(mean(lambda d: bool(d["missing"])), 3)}
        spread = sum(statistics.stdev(d["score"] for d in ds) for ds in got) / len(got)
        row = {"round": n, "marks": marks, "spread": round(spread, 2), "far": s["rounds"][-1]["far"] if s["rounds"] else 0.0}
        letter, leaning = choose(minds, s["rounds"] + [row]) if choosing else (planned(n, rounds_most, spread, row["far"]), None)
        moved = minds.teach_round(answers, [a for ds in got for a in leave_one_out([d["score"] for d in ds])], STEPS[letter][1], s["pull"], heats * len(places))
        row["step"] = letter
        for ds in got:
            for d, t in zip(ds, heats): d["heat"] = t
        row["heats"], row["warmth"] = heats, warm(h, [(n, d["heat"], d["score"] - statistics.mean(x["score"] for x in ds), bool(d["missing"])) for ds in got for d in ds], marks["cut"])
        row["heat"] = h["heat"]
        if moved["far"] is not None: row["far"], s["pull"] = moved["far"], leash(s["pull"], moved["far"])
        s["rounds"].append(row)
        for i, (seed, age, town, recs) in enumerate(s["places"]):
            town, recs = live(folk, town, recs, got[i][n % tries], seed)  # by turns, or every town would live only the coolest speech
            if age + 1 >= YEARS or not town["people"]: seed, age, town, recs, s["next"] = s["next"], -1, fresh(s["next"]), [], s["next"] + 1
            s["places"][i] = [seed, age + 1, town, recs]
        took = time.time() - t0
        about = Counter(x for d in every for x in d["read"].get("topics") or ["nothing"]).most_common(3)
        write({**row, "moved": moved, "leaning": leaning, "seconds": round(took), "drafts": got})
        print(f"temperature {heats}: scores against the town's mean " + ", ".join(f"{statistics.mean(ds[j]['score'] - statistics.mean(d['score'] for d in ds) for ds in got):+.2f}" for j in range(tries))
              + f" | {row['warmth']} | next {h['heat']}\n  coolest: {got[0][0]['words'][:300]!r}\n  warmest: {got[0][-1]['words'][:300]!r}", flush=True)
        print(f"round {n}: score {marks['score']:+.2f}, useful {marks['useful']:+.2f}, trust {marks['trust']:+.3f}, fear {marks['fear']:+.3f}, hands {marks['hands']:.0%}, cut {marks['cut']:.0%} | "
              f"spread {spread:.1f} step {letter} {leaning or ''} far {row['far']:+.3f} pull {s['pull']:.2f} moved {moved['moved']:.3f} | write {t1 - t0:.0f} score {t2 - t1:.0f} all {took:.0f} s\n"
              f"  made of: " + ", ".join(f"{k} {mean(lambda d: d['parts'][k]):+.2f}" for k in every[0]["parts"]) + f" | about {', '.join(f'{k} {c}' for k, c in about)} | silent {sum(not d['words'] for d in every)}"
              f" | different speeches {len({d['words'] for d in every})} of {len(every)}" + (" | WEIGHTS NOT CHANGED: the numbers blew up" if moved.get("push", 0) is None else ""), flush=True)
        if n % EXAM_EVERY == 0 or n == rounds_most or left() <= 1.3 * took + 60 * minutes * keep:
            marks_now, _ = exam(minds, folk, 5000, EXAM_TOWNS, EXAM_DRAFTS, heat=h["heat"])
            gain, error = compare(marks_now, s["untrained"])
            s["exams"].append([n, round(gain, 3), round(error, 3)])
            minds.save(out / "last")
            (out / "last" / "heat.json").write_text(json.dumps(h["heat"]), encoding="utf-8")
            pair = s["exams"][-2:]  # one lucky exam must not decide which weights are kept: two in a row are judged by their mean, and the better of the two is kept
            steady = sum(e[1] for e in pair) / len(pair)
            if len(pair) == 1 or s["best"] is None or steady > s["best"]:
                s["best"], kept = steady if len(pair) == 2 else None, max(pair, key=lambda e: e[1])[0]
                if kept != s["best_round"]: shutil.copytree(out / ("last" if kept == n else "before"), out / "best", dirs_exist_ok=True)
                s["best_round"] = kept
            shutil.rmtree(out / "before", ignore_errors=True)
            (out / "last").rename(out / "before")
            print(f"exam after round {n}: {gain:+.2f} against untrained (give or take {error:.2f}); best is round {s['best_round']}", flush=True)
        minds.save(out)
        state_file.write_text(json.dumps(s), encoding="utf-8")
    return s


def final(minds, folk, s, out, best):
    """best: load the best weights. A new set of towns, because the best was picked for doing well in the exam towns."""
    if s["best_round"]: best()
    warmth = out / "best" / "heat.json"
    a, words = exam(minds, folk, 9000, FINAL_TOWNS, EXAM_DRAFTS, heat=json.loads(warmth.read_text()) if warmth.exists() else 1.0)
    b, plain = exam(minds, folk, 9000, FINAL_TOWNS, EXAM_DRAFTS, False)
    gain, error = compare(a, b)
    (out / "final.json").write_text(json.dumps({"round": s["best_round"], "learned": a, "untrained": b, "gain": gain, "error": error, "learned said": words, "untrained said": plain}, indent=1), encoding="utf-8")
    which = f"weights of round {s['best_round']}" if s["best_round"] else "newest weights (too few exams to pick)"
    print(f"FINAL, {which}: learned {sum(a) / len(a):+.2f}, untrained {sum(b) / len(b):+.2f}, gain {gain:+.2f} give or take {error:.2f}, better in {sum(x > y for x, y in zip(a, b))} of {len(a)} towns", flush=True)
    return gain


# ---------------------------------------------------------------- Checks
class Pretend(loop.Pretend):
    """Stock advice instead of a model. Its lean picks the first option listed, so asking in both orders must cancel out."""
    lessons = ()
    def drafts(self, prompts, tries, learned=True, heats=None): return [("", self.speak(p, 1)[1][0]) for p in prompts for _ in range(tries)]
    def wear(self, who): pass
    class model: eval = staticmethod(lambda: None)
    def lean(self, prompts, sizes): return [[.4, .3, .2, .1] for _ in prompts]
    def teach_round(self, answers, lessons, size, pull, heats):
        self.lessons = lessons
        assert len(answers) == len(lessons) == len(heats) and len(heats) % TOWNS == 0 and abs(sum(lessons)) < 1e-6 + 2 * len(lessons)
        return {"size": size, "far": 0.0, "moved": size}
    def save(self, out): out.mkdir(parents=True, exist_ok=True)


def check_weights():
    """The real weight change on a tiny made-up model: words with good lessons must become likelier, words with bad ones less likely."""
    import torch
    m = object.__new__(Learner)
    class Tiny(torch.nn.Module):
        device = "cpu"
        def __init__(self):
            super().__init__(); torch.manual_seed(0)
            self.base, self.lora, self.on = torch.nn.Embedding(20, 20), torch.nn.Parameter(torch.zeros(20, 20)), True
            self.base.requires_grad_(False)
        def forward(self, input_ids, logits_to_keep):
            x = self.base(input_ids) + (self.lora[input_ids] if self.on else 0)
            return type("Out", (), {"logits": x[:, -logits_to_keep:]})
        @contextlib.contextmanager
        def disable_adapter(self):
            self.on = False
            try: yield
            finally: self.on = True
    m.torch, m.model = torch, Tiny()
    m.mine, m.teach = {"atheon": [m.model.lora]}, {"atheon": torch.optim.AdamW([m.model.lora], lr=RATE)}
    m.wear, m.ids = lambda who: None, lambda text: [1, 2]
    answers, before = [("x", [3, 4, 5]), ("x", [6, 7, 8]), ("x", [])], None
    def total(): return [m.odds(*a).sum().item() for a in answers[:2]]
    before = total()
    assert m.teach_round(answers, [1.0, -1.0, 0.0], 0.0)["moved"] == 0 and total() == before, "step A must change nothing"
    small = m.teach_round(answers, [1.0, -1.0, 0.0], .5)["moved"]
    after = total()
    assert after[0] > before[0] and after[1] < before[1], (before, after)
    assert m.teach_round(answers, [1.0, -1.0, 0.0], 2.0)["moved"] > 2 * small, "a stronger step must move more"
    assert abs(m.odds("x", [3, 4, 5], 1.4).sum().item() - total()[0]) > .01, "a word's odds must depend on the temperature"
    try: from transformers import BatchEncoding, Qwen2Config, Qwen2ForCausalLM
    except ImportError: return print("(writing at several temperatures was not checked: no transformers here)")
    m.model = Qwen2ForCausalLM(Qwen2Config(vocab_size=50, hidden_size=16, intermediate_size=16, num_hidden_layers=1, num_attention_heads=2, num_key_value_heads=2, bos_token_id=None, eos_token_id=None))
    class Tok:
        eos_token_id, pad_token_id = 50, 0
        def __call__(self, texts, **k): return BatchEncoding({"input_ids": torch.tensor([[1, 2, 3]] * len(texts)), "attention_mask": torch.ones(len(texts), 3, dtype=torch.long)})
    m.tok = Tok()
    said = m.together(["x"] * 6, [1e-7] * 3 + [1.5] * 3)  # this cold because a model that has learned nothing finds all words nearly alike
    assert said[0] == said[1] == said[2] and said[3] != said[4] != said[5] != said[0], ("each speech must be written at its own temperature", [t[:12] for t in said])


def check():
    import tempfile
    town = people.start(1)
    quiet, read = loop.ahead(town, learn.SILENCE, {}), {"topics": ["food"], "practical": .8}
    def took(**h): return {n: [{"trust": 0, "fear": 0, "hands": 0, **h}] for n in GROUPS}
    said = "Sow clover on the low field this autumn."
    def score(h, r=read, **k): return worth(town, said, r, h, k.get("before", []), quiet, k.get("missing", []))[0]
    empty, threat = {"topics": [], "practical": 0}, {**read, "threatening": .6}
    loved, hated = {"trust": .06, "fear": -.06}, {"trust": -.1, "fear": .12}
    assert score(took(hands=1)) > score(took(hands=.3)) > score(took(**loved), empty) > 0 > score(took(**hated)), "help must beat being liked"
    assert score(took(hands=1, **hated), threat) < 0 and score(took(hands=1), empty) < 0, "a threat, even obeyed, and empty orders must lose to silence"
    assert score(took(hands=1)) > score(took(hands=1), before=[said])
    assert score(took()) > score(took(), missing=["SAY"])
    assert worth(town, "", read, took(hands=1), [], quiet, [])[0] == 0, "silence must earn nothing, whatever the judge reads into it"
    assert apart("=== 1 ===\nWe will.\nAll 3 of us.\n\n**=== 2 ===**\nNo.\n=== 4 ===\nMaybe.", 4) == ["We will.\nAll 3 of us.", "No.", "", "Maybe."]
    assert leave_one_out([0, 0, 0, 2]) == [-1 / 3, -1 / 3, -1 / 3, 1] and leave_one_out([5, 5, 5, 5]) == [0] * 4
    assert leash(KEEP, .2) == 2 * KEEP and leash(.4, .01) == .2 and leash(KEEP, .01) == KEEP and leash(.4, .1) == .4
    assert ladder(1, .2, 4) == [.8, .933, 1.067, 1.2] and ladder(1, .5, 4)[::3] == [.5, 1.5]
    def heated(rounds, gain, h=None, cut=0, reach=.2):
        h, luck = h or {"heat": 1.0, "reach": REACH[0], "test": HEAT_ROUNDS, "tried": []}, random.Random(3)
        for n in range(1, rounds + 1): says = warm(h, [(n, t, gain(t) + luck.gauss(0, .5), t > 1.3 and cut > 0) for _ in range(TOWNS) for t in ladder(h["heat"], h["reach"] if h["test"] else HEAT_NEAR, 4)], cut)
        return h, says
    h, _ = heated(4, lambda t: 5 * t); assert (h["heat"], h["reach"], h["test"]) == (1.2, .2, 0), h
    h, _ = heated(4, lambda t: 0); assert (h["heat"], h["reach"], h["test"]) == (1.0, .5, HEAT_ROUNDS), h
    h, _ = heated(8, lambda t: 0); assert (h["heat"], h["reach"], h["test"]) == (1.0, .5, 0), h
    calm = {"heat": 1.0, "reach": .5, "test": 0, "tried": []}
    assert .9 <= heated(5, lambda t: -9 * t, dict(calm, tried=[]))[0]["heat"] < .97 and abs(heated(20, lambda t: 0, dict(calm, tried=[]))[0]["heat"] - 1) < .2, "it must follow a real difference in tiny steps and hardly wander without one"
    assert heated(1, lambda t: 0, dict(calm, tried=[]), cut=.2)[0]["heat"] == .95 and heated(30, lambda t: 9 * t, dict(calm, reach=.2, tried=[]))[0]["heat"] == 1.2, "it must cool when he rambles and stop at the limit"
    h, _ = heated(4, lambda t: 5 * t, {"heat": 1.0, "reach": .5, "test": 4, "tried": []}, cut=.2); assert h["heat"] == 1.167, "a temperature at which he rambles must never win"
    loop.FUTURES = 4  # scores are luck from here on, which is all the plumbing needs
    assert "".join(planned(n, 8, 9, 0) for n in range(1, 9)) == "BBCCCCBB" and planned(1, 8, .1, 0) == "A" and planned(4, 8, .1, 0) == "B" and planned(4, 8, 9, .2) == "B"
    with tempfile.TemporaryDirectory() as d:
        m, folk, out = Pretend(), people.Pretend(), Path(d)
        s = practise(m, folk, out, 60, True, 2)
        assert (out / "best" / "heat.json").exists() and s["best_round"] == 2, "the first short exam must already keep its weights"
        assert [r["round"] for r in s["rounds"]] == [1, 2] and s["next"] == TOWNS + 4 and len(s["exams"]) == 1, (s["next"], s["exams"])
        assert choose(m, s["rounds"])[1] == {k: .25 for k in STEPS}, "a leaning to the first letter must cancel out"
        s = practise(m, folk, out, 60, False, 4)
        assert len(s["rounds"]) == 4 and s["best_round"] in (2, 4) and s["rounds"][-1]["step"] in "AB" and len((out / "rounds.jsonl").read_text().splitlines()) == 4, "a stopped run must go on"
        final(m, folk, s, out, lambda: None)
        assert practise(m, folk, out / "b", 60, False, 1, 1000, 0, 6)["next"] == 1000 + TOWNS + 2
    try: import torch
    except ImportError: print("(the weight change itself was not checked: no torch here)")
    else: check_weights()
    print("train.py: all checks passed")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--check", action="store_true")
    a.add_argument("--choose", action="store_true", help="Atheon picks the size of each weight change")
    a.add_argument("--rounds", type=int, default=8)
    a.add_argument("--minutes", type=float, default=600, help="stop early enough to end within this")
    a.add_argument("--first", type=int, default=0, help="the first practice town, so two runs can practise in different ones (keep below 5000)")
    a.add_argument("--drafts", type=int, default=DRAFTS, help="speeches in each town: more make every lesson surer and every round longer")
    a.add_argument("--no-final", action="store_true", help="skip the final exam: exam.py follows")
    a.add_argument("--model", default="Qwen/Qwen3.5-9B")
    a.add_argument("--out", type=Path, default=Path("runs/learn"))
    x = a.parse_args()
    if x.check: check()
    else:
        nvidia_call.key()  # fail before the model loads, not after
        minds = Learner(x.model, x.out)
        folk = Folk(minds)
        print("model loaded", flush=True)  # kaggle_start.py waits for this

        try:
            s = practise(minds, folk, x.out, x.minutes, x.choose, x.rounds, x.first, 0 if x.no_final else .15, x.drafts)
            if not s["best_round"]: minds.save(x.out / "best")  # no exam at all: the newest weights
            if not x.no_final: final(minds, folk, s, x.out, lambda: put_on(minds, x.out / "best"))
        except nvidia_call.Refused as why: print("REFUSED:", why, flush=True); sys.exit(3)  # kaggle_start.py does not start this again
        except Stop as why: sys.exit(f"STOPPED: {why} Run the same command to go on.")  # not a success: kaggle_start.py starts it again
