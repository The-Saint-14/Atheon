"""Trains on Kaggle's two GPUs and waits for the end, so it can run as a saved version (Save Version > Save & Run All):
no idle limit, and the files in /kaggle/working are kept. A draft session is closed after 40 idle minutes and loses them.

    python kaggle_start.py --rounds 8
    python kaggle_start.py --exam      the big exam (exam.py) of the weights in the notebook's input, a run's saved output

Two runs that differ in one thing, the size of each weight change: in learn-chosen Atheon picks it, in learn-rule it follows train.planned.
The NVIDIA key comes from the notebook's secret NVIDIA_API_KEY and goes only into the runs' environment.
"""
import os
import subprocess as sp
import sys
import time
from pathlib import Path

HERE, OUT = Path(__file__).parent, Path("/kaggle/working")
RUNS = {"learn-chosen": ["--choose"], "learn-rule": []}

from kaggle_secrets import UserSecretsClient
key = UserSecretsClient().get_secret("NVIDIA_API_KEY")
if "--exam" in sys.argv:
    found = sorted(Path("/kaggle/input").rglob("learn-rule/best/weights/atheon/adapter_model.safetensors"))
    if not found: sys.exit("No saved weights: add the output of the training run as an input of this notebook.")
    RUNS = {f"exam{h}": ["exam.py", "--half", str(h), "--saved", str(found[0].parents[4]), "--out", str(OUT / "exam")] for h in (0, 1)}
else:
    rounds = sys.argv[sys.argv.index("--rounds") + 1]
    RUNS = {name: ["train.py", "--out", str(OUT / name), "--rounds", rounds, *what] for name, what in RUNS.items()}
sp.run([sys.executable, "-m", "pip", "install", "-q", "-U", "transformers", "peft", "bitsandbytes", "accelerate"], check=True, stderr=sp.DEVNULL)
sp.run([sys.executable, "train.py", "--check"], cwd=HERE, check=True)  # with torch here, this also checks the weight change itself
runs = {}
for gpu, (name, what) in enumerate(RUNS.items()):
    env = {**os.environ, "NVIDIA_API_KEY": key, "CUDA_VISIBLE_DEVICES": str(gpu), "NVIDIA_PER_MINUTE": "30", "PYTHONUNBUFFERED": "1", "HF_HUB_DISABLE_PROGRESS_BARS": "1"}
    runs[name] = sp.Popen([sys.executable, *what], cwd=HERE, env=env,
                          stdin=sp.DEVNULL, stdout=open(OUT / f"{name}.log", "w"), stderr=sp.STDOUT)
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
if "--exam" in sys.argv: sp.run([sys.executable, "exam.py", "--sum", str(OUT / "exam")], cwd=HERE)
print({name: p.returncode for name, p in runs.items()})
sys.exit(any(p.returncode for p in runs.values()))
