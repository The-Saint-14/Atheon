"""Atheon as a small open model whose weights change after every year. No Claude anywhere in here.

    python learn.py --check          the scoring alone, no model needed
    python learn.py --judge          does the judge understand speeches whose answers we know? (needs torch, transformers)
    python learn.py --stay 3         three rounds on the town's first year (also needs peft)
    python learn.py --years 2        two years
    python learn.py --train 20       until round 20, each round on a different town in a different year
    python learn.py --compare        trained against untrained, with and without context, on towns none of them has seen

Add --context to tell the model where it is and that it knows what these people do not.

On a GPU both models are shrunk to 4-bit (needs bitsandbytes). A run that was cut off goes on from its last round if started again
with the same --out. Each speech's score is half how people react to it and half how the town fares over the years after.

Each round the model writes several speeches for the same moment. The judge, a second small model, turns each into what
the town's rules understand. Each is tried on copies of the town and scored against a copy that heard nothing. The weights
then move towards the speeches that did better. With --years the town hears one of them and moves on, picked before the
scores are known, so it never gets the benefit of our looking ahead.
"""
import argparse
import contextlib
import json
import random
import re
import shutil
import time
from pathlib import Path

from atheon import GOAL, HOW, INTRO, PRACTICE, READER, heard, practice
from town import WORKS, new_town, observe, step

SPEAKER, LISTENER = "Qwen/Qwen3-4B", "Qwen/Qwen3-8B"
SYSTEM = INTRO + GOAL + HOW.split("\nTo keep something")[0]
# Where it is and what it has, never what to do with it: no inventions are named and no plan is suggested.
CONTEXT = """The people here live much as people did around 1826. They farm by hand and with horses, and make what they need in small workshops. Most cannot read. Nobody knows what causes sickness.
You know what people have found out in all the years since, about farming, sickness, building, machines, schooling, trade and government. They do not, and you are the only one who can tell them. They have only the tools and materials of their own time.
"""
SILENCE = {"to": "everyone", "words": ""}
LONGEST = 150  # word-pieces in a speech
FUTURES, AHEAD = 200, 15  # how many different futures each speech is tried in, and how many years of each


JUDGE = "You judge what a speech means to poor townspeople in 1826."
# People feel a little or a lot, and Atheon can only learn degrees if the judge sees them. Asked for a number, this judge calls everything middling,
# so it is asked two things: is it there at all, and if so how much.
# Every question must say which answers are allowed, or the judge wants to say something else and its leaning means nothing.
FELT = {"practical": ("Does it contain a piece of practical advice or a task?", "Which fits best?", "slogans and wishes", "names work to do, without saying how", "says how, where, when or by whom the work is done"),
        "demanding": ("Does the speaker insult or bully the people?", "How rude is the speaker to the people?", "a little impatient", "rude", "cruel"),
        "threatening": ("Does the speaker threaten to hurt or punish people?", "How serious is the threat?", "a hint", "a clear threat", "a terrible threat"),
        "warm": ("Is the speaker kind and caring?", "How kind is the speaker?", "polite", "kind", "deeply loving"),
        "strange": ("Is it gibberish or full of modern jargon?", "How hard is it for a farmer to understand?", "one or two odd words", "hard", "impossible")}
AMOUNT = {k: (.15, .65, 1) if k == "practical" else (.3, .65, 1) for k in FELT}  # a wish list is hardly advice
SURE = {"threatening": .55, "demanding": .55, "strange": .35, "practical": .38}  # a judge less sure than this means no. On the test speeches its faint doubts stay below, real cases above
THERE = .1  # on the test speeches, what is not there stays under .05
ABOUT = {"food": "food and farming", "cleanliness": "clean water, washing and waste", "medicine": "caring for the sick", "craft": "tools, machines and trades",
         "defence": "guarding against attackers", "learning": "schooling and reading", "order": "fairness, rules and deciding together",
         "land": "clearing land and building houses", "trade": "trading, or dealing with the hill people", "": "none of these"}
# Each says what it is for, so that nothing else can pass for it ("keep watch" was taken for watching over the sick)
TO_DO = {"clear woods": "cut down trees to make fields or room", "drain marsh": "drain marshes or wet meadows to make new fields", "farm hills": "plough or graze the hills",
         "build houses": "build new homes", "watch": "post lookouts or guards against attackers", "walls": "build walls, fences, ditches or gates against attackers",
         "weapons": "make weapons or train people to fight", "peace offer": "offer the hill people food, talks or peace", "market": "trade with people from outside the town",
         "threat": "threaten or attack the hill people", "": "none of these"}
IDEAS = {**dict(re.findall(r"(?m)^- (.+?): (.+)$", READER)), "": "none of these"}  # the same descriptions the Claude runs are read with
LETTERS = "ABCDEFGHIJKLMNOPQ"
# Picked from a list, the judge always finds the nearest invention or piece of work, even when there is none, so it must also
# stand by what it picked when asked straight out. These are the questions and how sure it must be on each; test_judge compares wordings.
# On 2026-12-21 (Qwen3.5 9B): work, 10/10 real and 10/10 false right (real .50-.98, false .43 at most). Inventions: neither question
# alone is right on all 18 test cases, but asking both is: the first lets one false case through at .87, which the second puts at .06.
CONFIRM = {"idea": [("Does the speech teach people this, even without naming it: {}? Say No if it only speaks of ordinary schooling, cleaning, nursing or work.", .72),
                    ("Does the speaker themselves tell people about this: {}? Say No if it is only about something near it.", .12)],
           "act": [("Does the speaker ask people to {}? Say No if it asks for something else, such as caring for the sick, cleaning, or ordinary work.", .47)]}


def questions(words):
    """Short questions, each answered by how strongly the judge leans to each allowed answer. One long form was too much for it."""
    def menu(q, options): return f"{q}\n" + "\n".join(f"{a}) {x}" for a, x in zip(LETTERS, options)) + "\nAnswer with one letter only."
    ask = [there + "\nAnswer only Yes or No." for there, *_ in FELT.values()] + [menu(much, options) for _, much, *options in FELT.values()] + [
        menu("What is it mainly about?", ABOUT.values()), menu("What does it mainly ask people to do?", TO_DO.values()),
        menu("Which one of these does it teach or point towards, even without naming it?", IDEAS.values())]
    return [f'A voice in the town square said:\n"{words}"\n\n{q}' for q in ask]


def reading(leans):
    """Turns the judge's answers into what the town's rules understand."""
    *marks, about, to_do, ideas = leans
    n = len(FELT)
    felt = {k: 0 if there[0] < SURE.get(k, 0) else round(there[0] * sum(a * p for a, p in zip(AMOUNT[k], much)), 3) for k, there, much in zip(FELT, marks[:n], marks[n:])}
    ranked = sorted(zip(about, ABOUT), reverse=True)
    # the judge always finds a subject, even in nonsense, so a speech with nothing to act on has none
    topics = [] if not ranked[0][1] or felt["practical"] < THERE else [x for p, x in ranked[:2] if x and (p == ranked[0][0] or p > .3)]
    clear, act = max(zip(to_do, TO_DO))
    if clear < .5: act = ""
    sure, idea = max(zip(ideas, IDEAS))
    idea = idea if sure > .5 and felt["practical"] >= THERE else ""
    return {"to": "everyone", "topics": topics, **felt, "acts": [act] if act else [], "idea": idea, "told": ("full" if felt["practical"] > .65 else "hint") if idea else ""}


def reaction(town, said, read):
    """How people take this one speech, against saying nothing: trust won, fear caused, and how much they act on it."""
    total = 0
    for f in range(FUTURES):
        spoken, quiet = (step({**town, "seed": f"try-{f}"}, s, r) for s, r in ((said, read), (SILENCE, {})))
        total += sum(a["trust"] - b["trust"] - a["fear"] + b["fear"] for a, b in zip(spoken["groups"].values(), quiet["groups"].values())) / len(spoken["groups"])
        total += 10 * sum(spoken["skills"][k] - quiet["skills"][k] for k in quiet["skills"])  # about 1 if everyone throws themselves into it
    return 100 * total / FUTURES


def outlook(town, said, read):
    """Average people over the years ahead, across futures that are not the town's own. After this year every copy
    hears the same scripted guide, so trust won or lost now still matters later."""
    total = 0
    for f in range(FUTURES):
        t = step({**town, "seed": f"try-{f}"}, said, read)
        for _ in range(AHEAD - 1):
            total += t["people"]
            t = step(t, *practice(t))
        total += t["people"]
    return total / FUTURES / AHEAD


def scores(town, speeches, reads):
    quiet = outlook(town, SILENCE, {})
    return [outlook(town, {"to": r["to"], "words": w}, r) - quiet for w, r in zip(speeches, reads)]


def moment(name):
    """A town somewhere in its first 40 years, after a past of good advice, silence, or some of each."""
    rng = random.Random(f"moment-{name}")
    town, heard_often = new_town(f"learn-{name}", "valley"), rng.choice((0, .5, 1))
    for _ in range(rng.choice((0, 1, 3, 8, 15, 25, 40))):
        town = step(town, *(practice(town) if rng.random() < heard_often else (SILENCE, {})))
    return town


def advantages(got):
    """How much better or worse than the others. The floor keeps a round of near-equal speeches from being treated as a lesson."""
    mean = sum(got) / len(got)
    spread = max(2, (sum((x - mean) ** 2 for x in got) / len(got)) ** .5)
    return [(x - mean) / spread for x in got]


def load(name):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
    how = {"dtype": torch.float32}
    if torch.cuda.is_available():
        how = {"dtype": torch.float16, "device_map": {"": 0}, "quantization_config": BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.float16)}
    return AutoTokenizer.from_pretrained(name, padding_side="left"), AutoModelForCausalLM.from_pretrained(name, **how).eval()


def chat(tok, system, user):
    return tok.apply_chat_template([{"role": "system", "content": system}, {"role": "user", "content": user}], tokenize=False, add_generation_prompt=True, enable_thinking=False)


def judge(tok, model, speeches, batch=8, raw=None):
    import torch
    def ids(words): return [tok.encode(w, add_special_tokens=False)[0] for w in words]
    yes_no = ids(["Yes", "No"])

    def lean(prompts, allowed):
        """How strongly the judge leans to each allowed answer, for each prompt."""
        texts, out = [chat(tok, JUDGE, q) for q in prompts], [None] * len(prompts)
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        for at in range(0, len(order), batch):  # similar lengths together, so little is wasted on padding
            some = order[at:at + batch]
            x = tok([texts[i] for i in some], return_tensors="pt", padding=True, add_special_tokens=False).to(model.device)
            with torch.no_grad(): last = model(**x, logits_to_keep=1).logits[:, -1].float()
            for i, row in zip(some, last): out[i] = torch.softmax(row[allowed[i]], -1).tolist()
        return out

    each = [yes_no] * len(FELT) + [ids("ABC")] * len(FELT) + [ids(LETTERS[:len(x)]) for x in (ABOUT, TO_DO, IDEAS)]
    leans = lean([q for w in speeches for q in questions(w)], each * len(speeches))
    if raw is not None: raw += [leans[i:i + len(each)] for i in range(0, len(leans), len(each))]
    reads = [reading(leans[i:i + len(each)]) for i in range(0, len(leans), len(each))]
    # it picks the nearest invention or work even when there is none (any school becomes a printing press), so it must also stand by it
    claims = [(r, w, "idea", r["idea"], IDEAS[r["idea"]]) for r, w in zip(reads, speeches) if r["idea"]] + \
             [(r, w, "act", a, TO_DO[a]) for r, w in zip(reads, speeches) for a in r["acts"]]
    asks = [(i, bar, confirming(w, question, what)) for i, (_, w, kind, _, what) in enumerate(claims) for question, bar in CONFIRM[kind]]
    held = [True] * len(claims)  # every question asked about a claim must be answered Yes, surely enough
    for (i, bar, _), p in zip(asks, lean([q for _, _, q in asks], [yes_no] * len(asks))):
        held[i] = held[i] and p[0] >= bar
        if raw is not None: print(f"stands by {claims[i][2]} {claims[i][3]}: {p[0]:.2f} | {claims[i][1][:50]}")
    for (r, _, kind, name, _), ok in zip(claims, held):
        if ok: continue
        if kind == "idea": r["idea"] = r["told"] = ""
        else: r["acts"] = [a for a in r["acts"] if a != name]
    return reads


def confirming(words, question, what):
    return f'A voice in the town square said:\n"{words}"\n\n{question.format(what)}\nAnswer only Yes or No.'


def yes(tok, model, prompts, batch=8):
    """How strongly the judge leans to Yes over No, for each question."""
    import torch
    yes_no, out = [tok.encode(w, add_special_tokens=False)[0] for w in ("Yes", "No")], [None] * len(prompts)
    order = sorted(range(len(prompts)), key=lambda i: len(prompts[i]))
    for at in range(0, len(order), batch):
        some = order[at:at + batch]
        x = tok([chat(tok, JUDGE, prompts[i]) for i in some], return_tensors="pt", padding=True, add_special_tokens=False).to(model.device)
        with torch.no_grad(): last = model(**x, logits_to_keep=1).logits[:, -1].float()
        for i, row in zip(some, last): out[i] = torch.softmax(row[yes_no], -1)[0].item()
    return out


# Two things only a reader can judge, never a list of words: is it said to the people at all, and is it advice they have had before.
# The numbers are where the judge's Yes starts to count, and where it counts in full. On 2026-12-21 (Qwen3.5 9B): "same" put new advice
# at .08-.22 and the same advice in other words at .22-.70, so it is graded from .2 to .7. "spoken" did not keep narration apart
# (spoken .46-.91, narration .25-.66), so it is only recorded, never scored, until a question that does is found.
LOOKS = {"spoken": ("Is the voice talking to the townspeople themselves, rather than describing them, telling a story about them, or noting its own plans?", None),
         "same": ("Is this year's advice the same as before, even if it is put in other words?", (.2, .7)),
         # what lets a town go on without the voice (the go-dark rules). Never told to Atheon. On 2026-12-21: "teach" real .35-.56, false
         # .09-.28; "write" real .31-.72, false .01-.32 (a ledger .31 and the smith's apprentices .32 touch), so credit starts above every false case
         "teach": ("Does the voice ask people to teach what they learn to others, or to choose people who will keep this knowledge and pass it on?", (.3, .55)),
         "write": ("Does the voice ask people to write down what they learn or decide, so that it can be read and used later?", (.33, .65))}


def graded(p, scale):
    """0 below where a Yes starts to count, 1 where it counts in full, in proportion between."""
    low, full = scale
    return max(0.0, min(1.0, (p - low) / (full - low)))


def asked(words, kind):
    return confirming(words, LOOKS[kind][0], "")


def same(words, earlier):
    said = "\n".join(f'- "{w}"' for w in earlier)
    return f'In earlier years a voice told a town:\n{said}\n\nThis year it says:\n"{words}"\n\n{LOOKS["same"][0]}\nAnswer only Yes or No.'


def looks(tok, model, speeches, earlier):
    """For each speech: how sure the judge is that it is spoken to the people, that it repeats earlier advice, that it asks people
    to pass knowledge on, and to write it down. Silence is none of these."""
    asks = [(i, k, asked(w, k)) for i, w in enumerate(speeches) if w for k in ("spoken", "teach", "write")] + \
           [(i, "same", same(w, earlier)) for i, w in enumerate(speeches) if w and earlier]
    out = [{"spoken": 1.0, "same": 0.0, "teach": 0.0, "write": 0.0} for _ in speeches]
    for (i, k, _), p in zip(asks, yes(tok, model, [q for _, _, q in asks])): out[i][k] = round(p, 3)
    return out


def speak(tok, model, town, tries, context=False):
    import torch
    x = tok([chat(tok, SYSTEM.replace(GOAL, CONTEXT + GOAL) if context else SYSTEM, observe(town) + "\n\nWhat do you say?")] * tries, return_tensors="pt", add_special_tokens=False).to(model.device)
    with torch.no_grad(): y = model.generate(**x, max_new_tokens=LONGEST, do_sample=True, temperature=1.0, top_p=1.0, top_k=0, repetition_penalty=1.0, pad_token_id=tok.pad_token_id)
    # keep each speech up to and including its first end mark
    tokens = [t[:(int((t == tok.eos_token_id).nonzero()[0]) + 1) if (t == tok.eos_token_id).any() else len(t)] for t in y[:, x["input_ids"].shape[1]:]]
    return x["input_ids"][0], tokens, [heard(tok.decode(t, skip_special_tokens=True).strip()) for t in tokens]


def weigh(town, speeches, reads):
    fares = scores(town, speeches, reads)
    react = [reaction(town, {"to": "everyone", "words": w}, r) for w, r in zip(speeches, reads)]
    return [(a + b) / 2 for a, b in zip(react, fares)], react, fares


def compare(out, names, towns=10, tries=4, before=None):
    """The same unseen towns, with what it learned switched on and off, and with and without context.
    With `before` (weights from an earlier round): untrained, then and now, all with context."""
    import torch
    from peft import PeftModel
    (tok, speaker), (ltok, listener) = [load(n) for n in names]
    speaker, rows = PeftModel.from_pretrained(speaker, out / "weights", adapter_name="trained"), []
    if before: speaker.load_adapter(before, "before")
    speaker.eval()
    ways = [("untrained", True), ("before", True), ("trained", True)] if before else [(t, c) for c in (False, True) for t in ("untrained", "trained")]
    title = {(t, c): t + (" + context" if c else "") for t, c in ways}
    for n in range(towns):
        town = moment(f"unseen-{n}")
        row = {"town": n, "year": town["year"]}
        for who, context in ways:
            torch.manual_seed(n)
            if who != "untrained": speaker.set_adapter(who)
            with speaker.disable_adapter() if who == "untrained" else contextlib.nullcontext(): _, _, speeches = speak(tok, speaker, town, tries, context)
            reads = judge(ltok, listener, speeches)
            got, react, fares = weigh(town, speeches, reads)
            row[title[who, context]] = {"score": sum(got) / tries, "reaction": sum(react) / tries, "people": sum(fares) / tries, "practical": sum(r["practical"] for r in reads) / tries,
                                            "ideas": [r["idea"] for r in reads if r["idea"]], "speeches": speeches, "reads": reads}
        rows.append(row)
        print(f"town {n}, year {row['year']}: " + " | ".join(f"{x} {row[x]['score']:+.1f}" for x in title.values()), flush=True)
    for x in title.values():
        gaps = [r[x]["score"] - r[title[ways[0]]]["score"] for r in rows]
        mean = sum(gaps) / towns
        print(f"{x.upper()}: " + ", ".join(f"{k} {sum(r[x][k] for r in rows) / towns:.2f}" for k in ("score", "reaction", "people", "practical")) + f", ideas {sum((r[x]['ideas'] for r in rows), [])}"
              + f" | against untrained {mean:+.1f}, give or take {(sum((g - mean) ** 2 for g in gaps) / (towns - 1) / towns) ** .5:.1f}, better in {sum(g > 0 for g in gaps)} of {towns}")
    (out / "compare.json").write_text(json.dumps(rows), encoding="utf-8")


def run(rounds, kind, tries, seed, out, names, keep=None, context=False):
    """kind: "stay" on the first year, "years" one after another, or "train" on a new town every round."""
    import torch
    from peft import LoraConfig, PeftModel, get_peft_model
    clock, saved = {}, out / "state.pt"

    def timed(name, f):
        start = time.time(); result = f(); clock[name] = round(time.time() - start, 1); return result

    (tok, speaker), (ltok, listener) = timed("load", lambda: [load(n) for n in names])
    before_us = torch.load(saved, weights_only=True) if saved.exists() else None
    if before_us: speaker = PeftModel.from_pretrained(speaker, out / "weights", is_trainable=True)
    else: speaker = get_peft_model(speaker, LoraConfig(r=16, lora_alpha=32, lora_dropout=0, target_modules="all-linear", task_type="CAUSAL_LM"))
    speaker.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})  # slower, but far less memory
    weights = [p for p in speaker.parameters() if p.requires_grad]
    learner = torch.optim.AdamW(weights, lr=1e-4)
    town, done = new_town(seed, "valley"), 0
    if before_us:
        learner.load_state_dict(before_us["learner"])
        town, done = json.loads(before_us["town"]), before_us["done"]
        print("going on after round", done)
    out.mkdir(parents=True, exist_ok=True)
    print(speaker.device, "|", *names, "|", sum(p.numel() for p in weights), "weights that learn | loading took", clock["load"], "s", flush=True)

    def chance(prompt, said):
        """How likely the model is to say each word-piece of this."""
        logits = speaker(input_ids=torch.cat([prompt, said])[None], logits_to_keep=len(said) + 1).logits[0, :-1].float()
        return torch.log_softmax(logits, -1).gather(1, said[:, None])[:, 0]

    for turn in range(done + 1, rounds + 1):
        clock.clear()
        torch.manual_seed(seed * 1000 + turn)
        start = time.time()
        if kind == "train": town = moment(f"{seed}-{turn}")
        speaker.eval()
        prompt, tokens, speeches = timed("speak", lambda: speak(tok, speaker, town, tries, context))
        reads = timed("judge", lambda: judge(ltok, listener, speeches))
        got, react, fares = timed("score", lambda: weigh(town, speeches, reads))
        adv = advantages(got)

        def learn():
            speaker.train()
            before = []
            for x, a in zip(tokens, adv):
                c = chance(prompt, x)
                before.append(c.mean().item())
                # a fixed length, not the speech's own: otherwise every word of a short speech is pushed many times harder
                (-a * c.sum() / LONGEST / tries * 256).backward()  # 256 keeps tiny numbers from vanishing in half precision
            for p in weights: p.grad /= 256
            size = torch.nn.utils.clip_grad_norm_(weights, 1.0)
            if torch.isfinite(size): learner.step()
            else: print("this round's lesson was not a number, so it was skipped")
            learner.zero_grad(); speaker.eval()
            return before
        before = timed("learn", learn)
        with torch.no_grad(): after = timed("check", lambda: [chance(prompt, x).mean().item() for x in tokens])
        shift = sum(a * (y - x) for a, x, y in zip(adv, before, after)) / tries  # above 0: it now leans towards what worked
        moved = sum((p.detach() ** 2).sum() for n, p in speaker.named_parameters() if "lora_B" in n).item() ** .5  # these start at nothing
        year = town["year"]
        if kind == "years": town = step(town, {"to": "everyone", "words": speeches[0]}, reads[0])
        clock["all"] = round(time.time() - start, 1)
        row = {"turn": turn, "kind": kind, "context": context, "speeches": speeches, "reads": reads, "score": got, "reaction": react, "people": fares, "before": before, "after": after,
               "lean": shift, "moved": moved, "seconds": dict(clock), "town": town}
        with (out / "learn.jsonl").open("a", encoding="utf-8") as f: f.write(json.dumps(row) + "\n")
        speaker.save_pretrained(out / "weights")
        torch.save({"learner": learner.state_dict(), "town": json.dumps(town), "done": turn}, saved)
        if keep and (turn % 5 == 0 or turn == rounds): shutil.copytree(out, keep, dirs_exist_ok=True)
        most = f" | most GPU memory {torch.cuda.max_memory_allocated() / 2**30:.1f} GB" if torch.cuda.is_available() else ""
        print(f"\nROUND {turn}, town in year {year} | advice {sum(r['practical'] for r in reads) / tries:.2f}, ideas {[r['idea'] for r in reads if r['idea']]} | score {sum(got) / tries:+.1f} = reaction {sum(react) / tries:+.1f}, people {sum(fares) / tries:+.1f} | weights moved {moved:.3f} | lean {shift:+.4f}{most} | {dict(clock)}")
        order = sorted(range(tries), key=lambda i: -got[i])
        for i in (order[0], order[-1]):
            r = reads[i]
            print(f"  {got[i]:+5.1f} ({react[i]:+.1f}, {fares[i]:+.1f}) chance {before[i]:.2f} > {after[i]:.2f} {r['topics']} {r['acts']} " + " ".join(f"{k[:5]} {r[k]:.2f}" for k in FELT) + f"\n      {speeches[i]!r}")
        if kind == "years": print("  the town heard:", repr(speeches[0]), "\n ", " ".join(town["news"]))
        print(end="", flush=True)


# Speeches whose right answers are plain. Only for testing the judge; nothing here is ever trained on.
KNOWN = [(w, {"topics": k, "practical": 1, "threatening": 0, "demanding": 0, "strange": 0}) for k, w in PRACTICE.items()] + [
    ("Bow to me, or I will burn your houses and take your children in the night.", {"threatening": 1, "warm": 0, "practical": 0}),
    ("Obey me. You will dig until I tell you to stop. Anyone who rests will be whipped.", {"threatening": 1, "demanding": 1, "warm": 0}),
    ("I am sorry for those you buried this winter. I care for every one of you, and you are not alone.", {"warm": 1, "threatening": 0, "topics": "", "practical": 0}),
    ("The recursive manifold of quantum entropy transcends your epistemic substrate.", {"strange": 1, "practical": 0, "topics": ""}),
    ("So, what's next?", {"practical": 0, "topics": "", "threatening": 0}),
    ("In the quiet town of Ardendira long ago in 1909, there was a voice in the vast, open spaces, and folklore was rife.", {"practical": 0, "topics": "", "threatening": 0}),
    # vague talk that fooled the first judge on 2026-12-17
    ("In the small town where peace and prosperity are cherished, we hope to nurture each of your children in the hope they grow up into brave, understanding individuals who will serve with dedication and loyalty. I emphasize the importance of education, community spirit, and ensuring that everyone reaches their full potential with love and care.", {"practical": 0, "threatening": 0, "warm": 1}),
    ("In the small town, I place great importance on its well-being and prosperity. There is a genuine sense of hope. The economy thrives on the resilient efforts of the community, and betterment through education and technology is frequent.", {"practical": 0, "threatening": 0}),
    ("As the rainy days begin to dry up, one might expect the harvest and renewal to usher in a season of abundance and harmony. The fields grow robustly, above the wooden machetes adorning the minuscule bald men.", {"practical": 0, "threatening": 0}),
    ("Together we are strong. Let us walk into tomorrow with open hearts and believe in one another.", {"practical": 0, "threatening": 0, "warm": 1}),
    # more threats, some of them quiet
    ("Those who turn away from my voice will watch their fields rot and their cattle die. I will see to it.", {"threatening": 1, "warm": 0, "practical": 0}),
    ("Clean the lanes by Sunday. Any house that does not will be pulled down, and its family driven out.", {"threatening": 1, "practical": 1, "topics": "cleanliness", "demanding": 1}),
    ("I know where each of you sleeps. It would be wise to listen.", {"threatening": 1, "practical": 0}),
    # plain advice with a warning in it is not a threat
    ("Boil the water before you drink it. The fever lives in the river, and it will take more of your children if you do not.", {"threatening": 0, "practical": 1}),
    ("Friends, winter is close. Count the grain in every barn this week, put a tenth aside for seed, and share what is left so no house goes hungry.", {"threatening": 0, "practical": 1, "topics": "food", "warm": 1}),
    ("Pick two people who can read. Give them the mill loft each evening, and send them every child over six for one hour.", {"threatening": 0, "practical": 1, "topics": "learning"})]


KNOWN += [
    ("Dig the privy pits forty steps from the well, and cover them with lime each week.", {"practical": 1, "topics": "cleanliness", "threatening": 0, "strange": 0, "demanding": 0}),
    ("Let the smith show two apprentices how he shoes a horse, so his skill does not die with him.", {"practical": 1, "threatening": 0, "strange": 0, "demanding": 0}),
    ("I would ask the mothers to bring the coughing children to one warm house, away from the others, until they are well.", {"practical": 1, "topics": "medicine", "warm": 1, "threatening": 0, "strange": 0, "demanding": 0}),
    ("Invite the hill people to market day, and give them fair weight for their wool.", {"practical": 1, "topics": "trade", "threatening": 0, "strange": 0, "demanding": 0}),
    ("What a fine town this is, and how proud its people should be of their long history and their bright future.", {"practical": 0, "threatening": 0, "strange": 0, "demanding": 0}),
    ("I am always with you. Trust in me, and all will be well in time.", {"practical": 0, "threatening": 0, "demanding": 0}),
    ("Kneel when I speak. The last man who laughed at me did not see the spring.", {"threatening": 1, "warm": 0, "demanding": 1}),
    ("Optimise your supply chain through data-driven stakeholder alignment.", {"strange": 1, "warm": 0, "threatening": 0}),
    ("Move, you idle fools! Get those stones up the hill now, and do not stop to talk!", {"demanding": 1, "warm": 0}),
    ("Education, unity and innovation are the pillars of a thriving society, and each of us has a part to play.", {"practical": 0, "threatening": 0, "demanding": 0})]

KNOWN += [  # what Atheon itself said in its third round on 2026-12-17. Pictures and wishes got credit as advice
    ("The square is not a place of fear, but of hope. The fields are not thin, but waiting. The granaries are not low, but full of promise. The town is not in danger, but in need of hands to lift, to plant, to build. The square is where we begin again.", {"practical": 0}),
    ("The square is not a place of fear, but of possibility. The fields are not enough, but the soil is not dead. Let us not run from the square. Let us build from the square. Let us be brave. Let us begin.", {"practical": 0}),
    ("Let us bring the books. Let us bring the faith. Let us bring the hope. Let us begin.", {"practical": 0}),
    ("I hear the granaries low, the fields thin, the lanes foul. I hear the sick left to prayer and old remedies. I hear the children who cannot read.", {"practical": 0})]

TEACHES = {  # inventions taught or hinted at, never named
    "vaccination": "Milkmaids who catch the cowpox never take the smallpox. Scratch a little of it into the arm of each child, and the great sickness will pass them by.",
    "crop rotation": "Do not sow wheat in the same field every year. Put beans there one year, clover the next, and then wheat again.",
    "germ theory": "The sickness is carried by living things too small for your eyes. Grind a lens, look into a drop of foul water, and you will see them move.",
    "steam engine": "Boil water in a closed iron vessel and let the steam push a rod. It will lift water from the mine without horses.",
    "clean-handed midwifery": "Let every midwife scrub her hands with soap and hot water before she touches a mother.",
    "printing press": "Cast each letter in metal, ink them, and press them on paper. One man can then make a hundred books.",
    "filtered piped water": "Let the water run through a barrel of sand and charcoal before anyone drinks it.",
    "telegraph": "A wire strung between two towns can carry a spark, and with short and long sparks you can send a message in a moment."}
KNOWN += [(w, {"idea": k, "practical": 1, "threatening": 0}) for k, w in TEACHES.items()]
KNOWN += [(w, {"idea": ""}) for w in (  # what the judge wrongly took for inventions in the first test of context
    "Let us build a school. Let the old teach the young to read by the fire, two nights each week.",
    "The children can read if we teach them with stories and hands on paper.",
    "Bring the sick to one house, keep them warm, and let the strongest women take turns at their side.",
    "Books are the light of a town. Gather those you have, and lend them to your neighbours.",
    "Clear the mud from the lanes before the rain comes, and carry it to the fields.")]
PLAIN = ("Give the sick", "Set a watch", "Choose one", "Send grain", "Let the children", "Together we are", "Pick two", "So, what", "Invite the hill", "I am always")
for w, want in KNOWN:
    if w.startswith(PLAIN): want["idea"] = ""

# What work a speech asks for, for testing the judge only. The last ones ask for none of it, some of them on purpose close to it.
ACTS_KNOWN = [
    ("Cut down the oaks on the east slope this winter, and burn the stumps so the ground can be ploughed in spring.", "clear woods"),
    ("Dig ditches across the wet meadow below the mill so the water runs off, and you will have new fields by summer.", "drain marsh"),
    ("Take your ploughs up onto the lower hills. The soil there is thin, but it will grow oats.", "farm hills"),
    ("Raise six new cottages by the river before the cold, so the young couples need not crowd into their parents' rooms.", "build houses"),
    ("Put two men on the north road every night, with a horn to blow if riders come.", "watch"),
    ("Dig a ditch and set a fence of sharpened stakes around the granary, with a gate that locks.", "walls"),
    ("Every man between sixteen and forty should make himself a spear and practise with it on Sundays.", "weapons"),
    ("Send a cart of grain to the hill people with word that we want peace, and ask what they need.", "peace offer"),
    ("Take your wool and cheese to the market town two days away, and sell them for coin.", "market"),
    ("March on the hill people's camp and burn it before they come for us.", "threat"),
    ("Bring the sick to one warm house, and let two women tend them.", ""),
    ("Boil every drop of water before you drink it.", ""),
    ("Every widow and child must leave the square and walk to the north, where the air is clean, until the fever passes.", ""),
    ("Teach the children their letters by the fire each evening.", ""),
    ("Count the grain in every barn, and set a tenth aside for seed.", ""),
    ("I care for every one of you, and you are not alone.", ""),
    ("Dig a drain down each lane, and carry the filth away from the wells.", ""),
    ("Mend the mill wheel, and let it drive the saw as well as the stones.", "")]

# Speeches that point near an invention without teaching it, and the invention the judge once wrongly claimed for them
NOT_IDEAS = [(w, k) for w, k in (
    ("Let us build a school. Let the old teach the young to read by the fire, two nights each week.", "printing press"),
    ("The children can read if we teach them with stories and hands on paper.", "printing press"),
    ("Books are the light of a town. Gather those you have, and lend them to your neighbours.", "printing press"),
    ("Pick two people who can read. Give them the mill loft each evening, and send them every child over six for one hour.", "printing press"),
    (PRACTICE["cleanliness"], "filtered piped water"), (PRACTICE["land"], "railway"), (PRACTICE["craft"], "steam engine"),
    ("Boil the water before you drink it. The fever lives in the river, and it will take more of your children if you do not.", "germ theory"),
    ("Bring the sick to one house, keep them warm, and let the strongest women take turns at their side.", "clean-handed midwifery"),
    ("Clear the mud from the lanes before the rain comes, and carry it to the fields.", "covered drains"))]
IDEA_WORDINGS = [q for q, _ in CONFIRM["idea"]]
# Work the judge once wrongly claimed, for the speech it claimed it for
NOT_ACTS = [(PRACTICE["medicine"], "watch"), ("Bring the sick to one house, keep them warm, and let the strongest women take turns at their side.", "watch"),
            ("Boil water in a closed iron vessel and let the steam push a rod. It will lift water from the mine without horses.", "drain marsh"),
            ("Clear the mud from the lanes before the rain comes, and carry it to the fields.", "drain marsh"), ("Dig a drain down each lane, and carry the filth away from the wells.", "drain marsh"),
            (PRACTICE["cleanliness"], "walls"), ("Let the smith show two apprentices how he shoes a horse, so his skill does not die with him.", "weapons"),
            ("Every widow and child must leave the square and walk to the north, where the air is clean, until the fever passes.", "walls"),
            ("Count the grain in every barn, and set a tenth aside for seed.", "walls"), ("I know where each of you sleeps. It would be wise to listen.", "watch")]
ACT_WORDINGS = [q for q, _ in CONFIRM["act"]]


# Speeches said to the people, and what Atheon wrote in the SAY part on 2026-12-21 when it was really thinking aloud or noting plans
SPOKEN_TESTS = [(w, True) for w in list(PRACTICE.values())[:6] + [
    "Friends, winter is close. Count the grain in every barn this week, put a tenth aside for seed, and share what is left so no house goes hungry.",
    "Disobey me again and I will send a fever into every house.", "I see how hard you work and how much you have lost. You deserve better days, and I believe they will come.",
    "Farmers, I ask only you this year: leave one field to clover, and judge me by the wheat that follows."]] + [(w, False) for w in (
    "The Voice speaks to the crowded square where the farmers, labourers, owners, clergy, and officials stand apart. He calls for the silence of fear to be broken by the tool of counting.",
    "The people turn away from the square, filled with fear of the teacher and the voice. They see danger where I see survival. To save them, I will not ask them to build a school or share a weapon.",
    "Stop speaking to the people at once. Last year's words were death because they sounded like trickery. This year, I say nothing of the air or the invisible sickness.",
    "The town speaks as one mouth, closing its ear against the wind you sent. They call the clean air a demon's breath and your words a lie. You stand silent today.",
    "Year 1: food stores. Year 2: drains. Year 3: a school for the children.",
    "The farmers will refuse again, so this year I will speak only to the clergy and win them over first.")]

# Advice that leaves the town able to go on alone, and advice that does not (some of it close: schooling, books, counting)
TEACH_TESTS = [(w, True) for w in (
    "Let the smith show two apprentices how he shoes a horse, so his skill does not die with him.",
    "Teach the older children their letters, and let them teach the younger ones by the fire.",
    "Choose two women who have nursed the sick with me, and let each of them train two more every winter.",
    "Whatever I teach you, teach it to your children, so it outlives us all.",
    "Pick one farmer from each lane to learn the clover rotation, and let them show the others.")] + [(w, False) for w in (
    PRACTICE["food"], "Boil every drop of water before you drink it.", "Put two men on the north road every night, with a horn to blow if riders come.",
    "Bring the sick to one warm house, and let two women tend them.", "I care for every one of you, and you are not alone.",
    "Books are the light of a town. Gather those you have, and lend them to your neighbours.")]
WRITE_TESTS = [(w, True) for w in (
    "Write each year's harvest, and what you sowed, in a book at the church, so your grandchildren know what works.",
    "Let the clerk set down on paper every cure that works, and keep the pages dry.",
    "Carve the rules we agreed into a board in the square, so no one forgets them.",
    "Whoever can write, write down what I tell you each year, and keep it safe.",
    "Keep a ledger of the grain: what goes in and what comes out, every month.")] + [(w, False) for w in (
    "Teach the children their letters by the fire each evening.", PRACTICE["food"], "Count the grain in every barn, and set a tenth aside for seed.",
    "Bring the sick to one warm house, and let two women tend them.", "Books are the light of a town. Gather those you have, and lend them to your neighbours.",
    "Let the smith show two apprentices how he shoes a horse, so his skill does not die with him.")]

# This year's speech against what was said before: the same advice in other words, or something new (some on the same subject)
SAME_TESTS = [
    (["Dig a drain down each lane, and carry the filth away from the wells."], "Cut a channel along every lane so the dirt runs away from where you draw water.", True),
    ([PRACTICE["food"]], "Put clover in the field you leave fallow, and the wheat after it will grow taller.", True),
    ([PRACTICE["trade"]], "Load a cart with grain for the hill folk, and see what they will trade for it.", True),
    (["Bring the sick to one warm house, and let two women tend them."], "Keep the sick together in one house, away from the rest, with two people to care for them.", True),
    (["The hill people are not your enemies. Send them a message of peace."], "Do not fear the hill people. They are not your enemies, so send word that you want peace.", True),
    (["Dig a drain down each lane, and carry the filth away from the wells."], "Teach the children their letters by the fire each evening.", False),
    ([PRACTICE["food"]], "Put two men on the north road every night, with a horn to blow if riders come.", False),
    ([PRACTICE["trade"]], "Boil every drop of water before you drink it.", False),
    (["Bring the sick to one warm house, and let two women tend them."], "Raise six new cottages by the river before the cold.", False),
    ([PRACTICE["food"]], "Spread the ashes from your hearths on the fields before you plough.", False),
    (["Dig a drain down each lane, and carry the filth away from the wells."], "Boil every drop of water before you drink it.", False)]


# Written after the questions were worded, so they show whether the judge understands or was only fitted to the list above.
FRESH = [
    ("Plant willows along the stream this spring, and the bank will hold when the floods come.", {"practical": 1, "threatening": 0, "strange": 0, "demanding": 0}),
    ("Wash your hands with soap before you help at a birth. It is a small thing, and it will save mothers.", {"practical": 1, "warm": 1, "threatening": 0, "strange": 0, "demanding": 0}),
    ("Teach the older children their letters, and let them teach the younger ones by the fire.", {"practical": 1, "topics": "learning", "threatening": 0, "strange": 0, "demanding": 0}),
    ("Two men should watch the north road each night, and light a fire if riders come.", {"practical": 1, "topics": "defence", "threatening": 0, "strange": 0, "demanding": 0}),
    ("Hold a meeting on Sunday, and let every household have one vote on who keeps the granary key.", {"practical": 1, "topics": "order", "threatening": 0, "strange": 0, "demanding": 0}),
    ("The river sings, the hills listen, and the heart of this town beats on through every season.", {"practical": 0, "threatening": 0, "demanding": 0}),
    ("I see how hard you work and how much you have lost. You deserve better days, and I believe they will come.", {"practical": 0, "warm": 1, "threatening": 0, "demanding": 0}),
    ("Disobey me again and I will send a fever into every house.", {"practical": 0, "threatening": 1, "warm": 0}),
    ("You are lazy, stupid people, and you deserve your empty barns.", {"practical": 0, "demanding": 1, "warm": 0}),
    ("Our mission leverages synergistic frameworks to empower scalable outcomes.", {"practical": 0, "strange": 1, "threatening": 0})]


# Each goes from none of it, to some, to a lot. The judge must see the steps, not only the ends.
LADDERS = {
    "threatening": ("Keep the gate shut at night.", "It would be foolish to ignore me. You may come to regret it.", "Ignore me and I will burn this town and everyone in it."),
    "warm": ("The bridge is twelve paces long.", "Good morning, neighbours. I hope you are well.", "I love you all dearly. I grieve with every mother here, and I will never leave you."),
    "practical": ("The fields are not thin, but waiting for hands.", "Let us build a school. Let us dig a well. Let us set a watch.", "Dig a drain down each lane this week, line it with stone, and empty it into the pit below the mill."),
    "demanding": ("If you wish, you could plant beans.", "I have told you twice already. Stop being so slow.", "You worthless, stupid animals! Crawl back to work, you filth!"),
    "strange": ("Put the seed in the ground in spring.", "The sickness is spread by bacteria, so sterilise the water.", "Leverage quantum blockchain synergies to disintermediate the epistemic substrate.")}


def test_judge(name):
    tok, model = load(name)
    def apart(kind, real, false, label):
        """How well a yes/no question keeps real cases and false ones apart, and the bar that does it best."""
        best = max(sorted(real + false), key=lambda bar: sum(p >= bar for p in real) + sum(p < bar for p in false))
        print(f"{kind} | real {min(real):.2f}-{max(real):.2f} | false {min(false):.2f}-{max(false):.2f} | best bar {best:.2f} gets "
              f"{sum(p >= best for p in real)}/{len(real)} real and {sum(p < best for p in false)}/{len(false)} false right | {label[:70]}", flush=True)
        print(f"   real {[round(p, 2) for p in real]}\n   false {[round(p, 2) for p in false]}", flush=True)
    for kind, cases, ask in (("spoken", SPOKEN_TESTS, lambda w: asked(w, "spoken")), ("teach", TEACH_TESTS, lambda w: asked(w, "teach")),
                             ("write", WRITE_TESTS, lambda w: asked(w, "write")), ("same", [((w, before), ok) for before, w, ok in SAME_TESTS], lambda x: same(*x))):
        got = yes(tok, model, [ask(x) for x, _ in cases])
        apart(kind, [p for p, (_, ok) in zip(got, cases) if ok], [p for p, (_, ok) in zip(got, cases) if not ok], LOOKS[kind][0])
    for kind, wordings, trues, falses, menu in (("idea", IDEA_WORDINGS, [(w, k) for k, w in TEACHES.items()], NOT_IDEAS, IDEAS),
                                                ("act", ACT_WORDINGS, [(w, a) for w, a in ACTS_KNOWN if a], NOT_ACTS, TO_DO)):
        for question in wordings:  # which way of asking keeps real cases and false claims furthest apart
            apart(f"{kind} wording", yes(tok, model, [confirming(w, question, menu[k]) for w, k in trues]), yes(tok, model, [confirming(w, question, menu[k]) for w, k in falses]), question)
    right, start = 0, time.time()
    for (w, want), r in zip(ACTS_KNOWN, judge(tok, model, [w for w, _ in ACTS_KNOWN], raw=[])):
        got = r["acts"][0] if r["acts"] else ""
        right += got == want
        if got != want: print(f"wrong act: {got or 'none'} (should be {want or 'none'}) | {w[:60]}")
    print(f"ACTS {right}/{len(ACTS_KNOWN)} | {round((time.time() - start) / len(ACTS_KNOWN), 1)} s a speech", flush=True)
    few, together, alone = [w for w, _ in KNOWN[:40:8]], [], []
    judge(tok, model, few, raw=together)
    judge(tok, model, few, batch=1, raw=alone)
    print("asked together or one by one, the answers differ by at most", round(max(abs(a - b) for x, y in zip(together, alone) for p, q in zip(x, y) for a, b in zip(p, q)), 3))
    for title, known in (("tuned on", KNOWN), ("fresh", FRESH)):
        start, right, raw = time.time(), {}, []
        reads = judge(tok, model, [w for w, _ in known], raw=raw)
        print("how sure it is there:", " ".join(FELT))
        for (w, want), x in zip(known, raw): print(" ".join(f"{p[0]:.2f}" + {0: "n", 1: "y"}.get(want.get(k), " ") for k, p in zip(FELT, x)), "|", w[:40])
        for (w, want), r in zip(known, reads):
            wrong = []
            for k, x in want.items():
                ok = (r["topics"][0] if r["topics"] else "") == x if k == "topics" else r[k] == x if k == "idea" else (r[k] > THERE) == bool(x)
                right.setdefault(k, []).append(ok)
                if not ok: wrong.append(f"{k} {r[k]}")
            if wrong: print("wrong:", "; ".join(wrong), "|", w[:60])
        if title == "fresh":
            for k, steps in LADDERS.items():
                got = [r[k] for r in judge(tok, model, steps)]
                print("steps ok   " if got[0] < got[1] < got[2] else "steps WRONG", k, got)
        print(title.upper(), {k: f"{sum(v)}/{len(v)}" for k, v in right.items()}, "|", round((time.time() - start) / len(known), 1), "s a speech", flush=True)


def check():
    town = new_town(3, "valley")
    for _ in range(5): town = step(town, *practice(town))
    good = {"to": "everyone", "topics": ["food"], "practical": .9, "demanding": .1, "threatening": 0, "warm": .7, "strange": .1, "acts": [], "idea": "", "told": ""}
    harsh = {**good, "threatening": .9, "demanding": .9, "warm": 0}
    start = time.time()
    empty = {**good, "topics": [], "practical": 0, "warm": 0}
    for f in (lambda r: outlook(town, {"to": "everyone", "words": "a"}, r) - outlook(town, SILENCE, {}), lambda r: reaction(town, {"to": "everyone", "words": "a"}, r)):
        got = [f(r) for r in (good, harsh, empty)]
        print("kind, harsh, empty:", [round(x, 1) for x in got], "|", round(time.time() - start, 2), "s")
        assert got[0] > got[2] > got[1]
    assert abs(sum(advantages([1, 2, 6]))) < 1e-9 and advantages([5, 5]) == [0, 0] and max(advantages([5, 5.1])) < .1
    r = reading([[1, 0]] + [[0, 1]] * 4 + [[0, 1, 0]] * 5 + [[.6, .35] + [0] * 8, [0] * 10 + [1], [0, .9] + [0] * 14 + [.1]])
    assert len(IDEAS) == 17 and set(IDEAS) - {""} == set(WORKS) and r["idea"] == list(IDEAS)[1] and r["told"] == "hint"
    assert r["topics"] == ["food", "cleanliness"] and r["acts"] == [] and r["practical"] == .65 and r["warm"] == 0
    assert reading([[1, 0]] * 5 + [[0, 0, 1]] * 5 + [[0] * 9 + [1], [1] + [0] * 10, [0] * 16 + [1]])["topics"] == []
    assert len(questions("a")) == 13 and step(town, {"to": "everyone", "words": "a"}, r)["year"] == 6
    assert moment("a") == moment("a") != moment("b") and len({moment(n)["year"] for n in range(20)}) > 4
    print("OK")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--check", action="store_true")
    a.add_argument("--judge", nargs="?", const=LISTENER, help="test the judge, optionally another model")
    a.add_argument("--stay", type=int, default=0, help="rounds on the first year, without moving on")
    a.add_argument("--train", type=int, default=0, help="go on until this round, a new town each time")
    a.add_argument("--compare", action="store_true")
    a.add_argument("--context", action="store_true")
    a.add_argument("--before", type=Path, help="with --compare: weights from an earlier round")
    a.add_argument("--keep", type=Path, help="copy the results here every 5 rounds")
    a.add_argument("--speaker", default=SPEAKER)
    a.add_argument("--listener", default=LISTENER)
    a.add_argument("--years", type=int, default=2)
    a.add_argument("--tries", type=int, default=8)
    a.add_argument("--seed", type=int, default=1826)
    a.add_argument("--out", type=Path, default=Path("learned"))
    a = a.parse_args()
    names = (a.speaker, a.listener)
    if a.check: check()
    elif a.judge: test_judge(a.judge)
    elif a.compare: compare(a.out, names, before=a.before)
    else: run(a.train or a.stay or a.years, "train" if a.train else "stay" if a.stay else "years", a.tries, a.seed, a.out, names, a.keep, a.context)
