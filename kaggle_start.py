"""Starts both runs on Kaggle's two GPUs and comes back at once. Run again to go on after a stop. Status: python kaggle_start.py --status

The NVIDIA key comes from the notebook's secret NVIDIA_API_KEY and goes only into the two runs' environment.
"""
import os
import subprocess as sp
import sys
from pathlib import Path

HERE, OUT = Path(__file__).parent, Path("/kaggle/working")
RUNS = {"learn": ("0", "28", ["--master", "--years", "25", "--exam", "8"]),  # GPU, NVIDIA calls a minute (35 between them), what to do
        "control": ("1", "7", ["--years", "25", "--still"])}


def alive(name):
    return sp.run(["pgrep", "-f", f"train.py --out {OUT / name} "], capture_output=True).returncode == 0


if "--status" in sys.argv:
    for name in RUNS:
        log = OUT / f"{name}.log"
        lines = [l for l in (log.read_text(errors="replace").splitlines() if log.exists() else []) if "it/s" not in l and "B/s" not in l and l.strip()]
        print(f"== {name}: {'running' if alive(name) else 'NOT running'}", *(l[:230] for l in lines[-14:]), sep="\n")
    print(sp.run(["nvidia-smi", "--query-gpu=index,memory.used,utilization.gpu", "--format=csv,noheader"], capture_output=True, text=True).stdout)
else:
    from kaggle_secrets import UserSecretsClient
    key = UserSecretsClient().get_secret("NVIDIA_API_KEY")
    sp.run([sys.executable, "-m", "pip", "install", "-q", "-U", "transformers", "peft", "bitsandbytes", "accelerate"], check=True)
    for name, (gpu, pace, what) in RUNS.items():
        if alive(name): print(name, "is already running"); continue
        env = {**os.environ, "NVIDIA_API_KEY": key, "CUDA_VISIBLE_DEVICES": gpu, "NVIDIA_PER_MINUTE": pace, "PYTHONUNBUFFERED": "1", "HF_HUB_DISABLE_PROGRESS_BARS": "1"}
        sp.Popen([sys.executable, "train.py", "--out", str(OUT / name), *what], cwd=HERE, env=env, start_new_session=True,
                 stdin=sp.DEVNULL, stdout=open(OUT / f"{name}.log", "a"), stderr=sp.STDOUT)
        print("started", name)
