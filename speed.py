"""Where does a round's time go, and what makes it faster? Kaggle, about 10 minutes: python speed.py --both
One GPU as we run now, the other with flash-linear-attention, the fast path for three quarters of Qwen3.5's layers."""
import os
import subprocess as sp
import sys
import time

if "--both" in sys.argv:
    sp.run([sys.executable, "-m", "pip", "install", "-q", "-U", "transformers", "peft", "bitsandbytes", "accelerate"], check=True, stderr=sp.DEVNULL)
    sp.run([sys.executable, "-m", "pip", "install", "-q", "--no-deps", "--target", "/kaggle/tmp_fla", "flash-linear-attention"], check=False)
    runs = []
    for gpu, (name, extra) in enumerate({"now": "", "fast": "/kaggle/tmp_fla"}.items()):
        env = {**os.environ, "CUDA_VISIBLE_DEVICES": str(gpu), "PYTHONPATH": extra, "NAME": name, "PYTHONUNBUFFERED": "1", "HF_HUB_DISABLE_PROGRESS_BARS": "1"}
        runs.append(sp.Popen([sys.executable, __file__], env=env, stderr=sp.STDOUT))
        time.sleep(200)  # loading together makes them collide
    sys.exit(max(r.wait() for r in runs))

import torch

import learn
import loop
import people
import train

name = os.environ["NAME"]
try:
    import fla
    print(name, "fla", fla.__version__)
except Exception as e: print(name, "no fla:", repr(e)[:150])
from pathlib import Path
m = train.Learner("Qwen/Qwen3.5-9B", Path("/kaggle/working/speed"))
folk = train.Folk(m)
print(name, "layer from", sorted({type(x).__module__ + "." + type(x).__name__ for x in m.model.modules() if "elta" in type(x).__name__ or "inear" in type(x).__name__ and "ttention" in type(x).__name__}))


def timed(what, f):
    torch.cuda.synchronize(); t = time.time()
    try: got = f()
    except Exception as e: print(f"{name} | {what}: FAILED {repr(e)[:160]}", flush=True); torch.cuda.empty_cache(); return None
    torch.cuda.synchronize()
    print(f"{name} | {what}: {time.time() - t:.1f} s, most memory {torch.cuda.max_memory_allocated() / 2**30:.1f} GB", flush=True)
    torch.cuda.reset_peak_memory_stats()
    return got


town = train.fresh(1)
text = learn.chat(m.tok, *loop.atheon_prompt(town, []))
said = "We are uneasy, but it asks little. Among ourselves some say it is a trick. This year we will boil the water and watch what comes of it."
asks = [people.read_prompt(n, people.TRIAL["clear"], said, q) for n in people.GROUPS for q, _ in people.ASKS.values()] * 3
timed("warm-up", lambda: folk.lean(asks[:8], None, 8))
for b in (8, 32, 64): timed(f"judge, 105 questions, {b} at a time", lambda: folk.lean(asks, None, b))
timed("clerk, 4 speeches", lambda: m.note([people.TRIAL["clear"], people.TRIAL["vague"], people.TRIAL["threat"], people.TRIAL["flattery"]]))
m.wear("atheon")
for b in (10, 24): timed(f"writing 100 word-pieces, {b} speeches", lambda: m.write([text] * b, 100)) if b == 10 else timed("writing 100 word-pieces, 24 speeches at once", lambda: m.model.generate(
    **m.tok([text] * 24, return_tensors="pt", add_special_tokens=False).to("cuda"), max_new_tokens=100, min_new_tokens=100, do_sample=True, pad_token_id=m.tok.pad_token_id))
answer = m.ids(said * 12)[:400]
timed("one weight change on 4 answers of 400 word-pieces, two passes", lambda: m.teach_round([(text, answer)] * 4, [1.0, -1.0, .5, -.5], 1.0))
