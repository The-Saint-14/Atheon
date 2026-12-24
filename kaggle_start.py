"""Trains on Kaggle's two GPUs and waits for the end, so it can run as a saved version (Save Version > Save & Run All):
no idle limit, and the files in /kaggle/working are kept. A draft session is closed after 40 idle minutes and loses them.

    python kaggle_start.py --rounds 30     two trainings, then the big exam (exam.py) of both
    python kaggle_start.py --exam          only the exam, of the weights in the notebook's input, a run's saved output

The two trainings follow the same rules in different towns, so a gain has to show twice.
The NVIDIA key comes from the notebook's secret NVIDIA_API_KEY and goes only into the runs' environment.
"""
import os
import subprocess as sp
import sys
import time
from pathlib import Path

HERE, OUT = Path(__file__).parent, Path("/kaggle/working")
TRAIN_MINUTES = 440  # then the exam (about 135) still ends well inside Kaggle's 12 hours

from kaggle_secrets import UserSecretsClient
key = UserSecretsClient().get_secret("NVIDIA_API_KEY")
sp.run([sys.executable, "-m", "pip", "install", "-q", "-U", "transformers", "peft", "bitsandbytes", "accelerate"], check=True, stderr=sp.DEVNULL)
for f in ("train.py", "exam.py"): sp.run([sys.executable, f, "--check"], cwd=HERE, check=True)  # with torch here, this also checks the weight change itself


def together(jobs):
    """One job on each GPU; shows their logs until both are over. True if both went well."""
    runs = {}
    for gpu, (name, what) in enumerate(jobs.items()):
        env = {**os.environ, "NVIDIA_API_KEY": key, "CUDA_VISIBLE_DEVICES": str(gpu), "NVIDIA_PER_MINUTE": "30", "PYTHONUNBUFFERED": "1", "HF_HUB_DISABLE_PROGRESS_BARS": "1"}
        runs[name] = sp.Popen([sys.executable, *map(str, what)], cwd=HERE, env=env, stdin=sp.DEVNULL, stdout=open(OUT / f"{name}.log", "w"), stderr=sp.STDOUT)
        # one at a time: two loading together collided over a shared file and one died (23 Dec 2026)
        while runs[name].poll() is None and "model loaded" not in (OUT / f"{name}.log").read_text(errors="replace"): time.sleep(3)
    shown = dict.fromkeys(runs, 0)
    while True:
        over = all(p.poll() is not None for p in runs.values())
        for name in runs:
            lines = (OUT / f"{name}.log").read_text(errors="replace").splitlines()
            for l in lines[shown[name]:]: print(f"[{name}] {l[:400]}", flush=True)
            shown[name] = len(lines)
        if over: break
        time.sleep(10)
    print({name: p.returncode for name, p in runs.items()}, flush=True)
    return not any(p.returncode for p in runs.values())


def exam(saved):
    good = together({f"exam{h}": ["exam.py", "--half", h, "--saved", saved, "--out", OUT / "exam"] for h in (0, 1)})
    sp.run([sys.executable, "exam.py", "--sum", OUT / "exam"], cwd=HERE)
    return good


if "--exam" in sys.argv:
    found = sorted(Path("/kaggle/input").rglob("learn-a/best/weights/atheon/adapter_model.safetensors"))
    if not found: sys.exit("No saved weights: add the output of the training run as an input of this notebook.")
    sys.exit(not exam(found[0].parents[4]))
rounds = sys.argv[sys.argv.index("--rounds") + 1]
good = together({f"learn-{n}": ["train.py", "--out", OUT / f"learn-{n}", "--rounds", rounds, "--first", first, "--minutes", TRAIN_MINUTES, "--no-final"] for n, first in (("a", 0), ("b", 1000))})
if not good: sys.exit("A training failed, so there is no exam. What was saved can be examined later with --exam.")
sys.exit(not exam(OUT))
