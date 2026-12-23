"""Trains on Kaggle's two GPUs and waits for the end, so it can run as a saved version (Save Version > Save & Run All):
no idle limit, and the files in /kaggle/working are kept. A draft session is closed after 40 idle minutes and loses them.

    python kaggle_start.py --minutes 35

Two runs that differ in one thing: in learn-chosen Atheon picks the size of each weight change, in learn-fixed it is always the usual one.
The NVIDIA key comes from the notebook's secret NVIDIA_API_KEY and goes only into the runs' environment.
"""
import os
import subprocess as sp
import sys
import time
from pathlib import Path

HERE, OUT = Path(__file__).parent, Path("/kaggle/working")
RUNS = {"learn-chosen": ["--choose"], "learn-fixed": []}

from kaggle_secrets import UserSecretsClient
key = UserSecretsClient().get_secret("NVIDIA_API_KEY")
minutes = sys.argv[sys.argv.index("--minutes") + 1]
sp.run([sys.executable, "-m", "pip", "install", "-q", "-U", "transformers", "peft", "bitsandbytes", "accelerate"], check=True, stderr=sp.DEVNULL)
sp.run([sys.executable, "train.py", "--check"], cwd=HERE, check=True)  # with torch here, this also checks the weight change itself
runs = {}
for gpu, (name, what) in enumerate(RUNS.items()):
    env = {**os.environ, "NVIDIA_API_KEY": key, "CUDA_VISIBLE_DEVICES": str(gpu), "NVIDIA_PER_MINUTE": "30", "PYTHONUNBUFFERED": "1", "HF_HUB_DISABLE_PROGRESS_BARS": "1"}
    runs[name] = sp.Popen([sys.executable, "train.py", "--out", str(OUT / name), "--minutes", minutes, *what], cwd=HERE, env=env,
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
print({name: p.returncode for name, p in runs.items()})
sys.exit(any(p.returncode for p in runs.values()))
