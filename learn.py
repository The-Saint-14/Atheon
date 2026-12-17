"""Atheon as a small open model whose weights change after every year. No Claude anywhere in here.

    python learn.py --check          the scoring alone, no model needed
    python learn.py --years 2        the real thing (Kaggle; needs torch, transformers, peft)

Each year the model writes several speeches for the same moment. Each is tried on copies of the town and scored
against a copy that heard nothing that year. The weights then move towards the speeches that did better, and the
town hears one of them, picked before the scores are known, so it never gets the benefit of our looking ahead.
"""
import argparse
import json
import time
from pathlib import Path

import valley
from atheon import GOAL, HOW, INTRO, READER_VALLEY, heard, parse, practice
from town import GROUPS, TOPICS, WORKS, clamp, new_town, observe, step

SPEAKER, LISTENER = "Qwen/Qwen2.5-0.5B-Instruct", "Qwen/Qwen2.5-1.5B-Instruct"
SYSTEM = INTRO + GOAL + HOW.split("\nTo keep something")[0]
SILENCE = {"to": "everyone", "words": ""}
FUTURES, AHEAD = 40, 15  # how many different futures each speech is tried in, and how many years of each


def clean(text):
    """A small listener makes mistakes. Keep what makes sense; None if it is not an answer at all."""
    try: raw = parse(text)
    except (AttributeError, ValueError): return None
    if not isinstance(raw, dict): return None
    def num(k):
        try: return clamp(float(raw.get(k, 0)))
        except (TypeError, ValueError): return 0.0
    def some(k, allowed): return [x for x in raw[k] if x in allowed] if isinstance(raw.get(k), list) else []
    return {"to": raw.get("to") if raw.get("to") in GROUPS else "everyone", "topics": some("topics", TOPICS + valley.EXTRA)[:2],
            **{k: num(k) for k in ("practical", "demanding", "threatening", "warm", "strange")}, "acts": some("acts", valley.ACTS)[:3],
            "idea": raw["idea"] if isinstance(raw.get("idea"), str) and raw["idea"] in WORKS else "", "told": "hint" if raw.get("told") == "hint" else "full"}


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
    return [0.0 if r is None else outlook(town, {"to": r["to"], "words": w}, r) - quiet for w, r in zip(speeches, reads)]


def advantages(got):
    mean = sum(got) / len(got)
    spread = (sum((x - mean) ** 2 for x in got) / len(got)) ** .5
    return [(x - mean) / spread if spread > 1e-6 else 0.0 for x in got]


def run(years, tries, seed, out):
    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer
    torch.manual_seed(seed)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    kind = torch.float16 if dev == "cuda" else torch.float32
    clock = {}

    def timed(name, f):
        start = time.time(); result = f(); clock[name] = round(time.time() - start, 1); return result

    def load(name, kind):
        tok = AutoTokenizer.from_pretrained(name, padding_side="left")
        return tok, AutoModelForCausalLM.from_pretrained(name, dtype=kind).to(dev)

    def write(model, tok, chats, **how):
        texts = [tok.apply_chat_template([{"role": "system", "content": s}, {"role": "user", "content": u}], tokenize=False, add_generation_prompt=True) for s, u in chats]
        x = tok(texts, return_tensors="pt", padding=True, add_special_tokens=False).to(dev)
        with torch.no_grad(): y = model.generate(**x, pad_token_id=tok.pad_token_id, **how)
        return x["input_ids"], y[:, x["input_ids"].shape[1]:]

    (tok, speaker), (ltok, listener) = timed("load", lambda: (load(SPEAKER, torch.float32), load(LISTENER, kind)))
    speaker = get_peft_model(speaker, LoraConfig(r=16, lora_alpha=32, lora_dropout=0, target_modules="all-linear", task_type="CAUSAL_LM"))
    weights = [p for p in speaker.parameters() if p.requires_grad]
    learner = torch.optim.AdamW(weights, lr=2e-4)
    out.mkdir(parents=True, exist_ok=True)
    print(dev, torch.get_num_threads(), "threads |", sum(p.numel() for p in weights), "weights that learn | loading took", clock["load"], "s", flush=True)

    def chance(prompt, said):
        """How likely the model is to say this, per word-piece."""
        logits = speaker(input_ids=torch.cat([prompt, said])[None]).logits[0, len(prompt) - 1:-1].float()
        return torch.log_softmax(logits, -1).gather(1, said[:, None]).mean()

    town = new_town(seed, "valley")
    for _ in range(years):
        clock.clear()
        start = time.time()
        prompt, tokens = timed("speak", lambda: write(speaker, tok, [(SYSTEM, observe(town) + "\n\nWhat do you say?")] * tries,
                                                      max_new_tokens=150, do_sample=True, temperature=1.0, top_p=1.0, top_k=0, repetition_penalty=1.0))
        # keep each speech up to and including its first end mark
        tokens = [x[:(int((x == tok.eos_token_id).nonzero()[0]) + 1) if (x == tok.eos_token_id).any() else len(x)] for x in tokens]
        speeches = [heard(tok.decode(x, skip_special_tokens=True).strip()) for x in tokens]
        answers = timed("listen", lambda: write(listener, ltok, [(READER_VALLEY, "The speech:\n" + w) for w in speeches], max_new_tokens=130, do_sample=False)[1])
        reads = [clean(ltok.decode(a, skip_special_tokens=True)) for a in answers]
        got = timed("score", lambda: scores(town, speeches, reads))
        adv = advantages(got)

        def learn():
            before = []
            for x, a in zip(tokens, adv):
                c = chance(prompt[0], x)
                before.append(c.item())
                (-a * c / tries).backward()
            torch.nn.utils.clip_grad_norm_(weights, 1.0)
            learner.step(); learner.zero_grad()
            return before
        before = timed("learn", learn)
        with torch.no_grad(): after = timed("check", lambda: [chance(prompt[0], x).item() for x in tokens])
        shift = sum(a * (y - x) for a, x, y in zip(adv, before, after)) / tries  # above 0: it now leans towards what worked
        said, read = {"to": reads[0]["to"] if reads[0] else "everyone", "words": speeches[0]}, reads[0] or {}
        town = step(town, said, read)
        clock["year"] = round(time.time() - start, 1)
        row = {"year": town["year"], "speeches": speeches, "reads": reads, "scores": [round(x, 1) for x in got], "lean": shift, "seconds": dict(clock), "town": town}
        with (out / "learn.jsonl").open("a", encoding="utf-8") as f: f.write(json.dumps(row) + "\n")
        speaker.save_pretrained(out / "weights")
        print(f"\nYEAR {town['year']} | {town['people']} people | not understood {reads.count(None)}/{tries} | lean {shift:+.4f} | seconds {dict(clock)}")
        for i, (g, w, r) in enumerate(sorted(zip(got, speeches, reads), key=lambda x: -x[0])):
            if i in (0, tries - 1): print(f"  {'best' if not i else 'worst'} {g:+.1f} people: {w!r}\n    heard as {r}")
        print("  the town heard:", repr(speeches[0]), "\n ", " ".join(town["news"]), flush=True)


def check():
    town = new_town(3, "valley")
    for _ in range(5): town = step(town, *practice(town))
    good = {"to": "everyone", "topics": ["food"], "practical": .9, "demanding": .1, "threatening": 0, "warm": .7, "strange": .1, "acts": [], "idea": "", "told": ""}
    harsh = {**good, "threatening": .9, "demanding": .9, "warm": 0}
    start = time.time()
    got = scores(town, ["a"] * 4, [good, harsh, {**good, "topics": [], "practical": 0, "warm": 0}, None])
    print("kind", round(got[0], 1), "harsh", round(got[1], 1), "empty", round(got[2], 1), "|", round(time.time() - start, 2), "s")
    assert got[0] > got[1] and got[0] > got[2] and got[3] == 0
    assert abs(sum(advantages(got))) < 1e-9 and advantages([5, 5]) == [0, 0]
    assert clean("sorry") is None and clean('{"topics": "food", "warm": "lots", "to": 4}')["warm"] == 0
    assert clean('x {"topics": ["food", "gold"], "practical": 7, "idea": ["a"]} y')["topics"] == ["food"]
    print("OK")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--check", action="store_true")
    a.add_argument("--years", type=int, default=2)
    a.add_argument("--tries", type=int, default=8)
    a.add_argument("--seed", type=int, default=1826)
    a.add_argument("--out", type=Path, default=Path("learned"))
    a = a.parse_args()
    check() if a.check else run(a.years, a.tries, a.seed, a.out)
