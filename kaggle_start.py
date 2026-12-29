"""Trains on Kaggle's two GPUs and waits for the end, so it can run as a saved version (Save Version > Save & Run All):
no idle limit, and the files in /kaggle/working are kept. A draft session is closed after 40 idle minutes and loses them.

    python kaggle_start.py --rounds 30     two trainings, then the big exam (exam.py) of both
    add --train-only                       leaves the big exam for another version, so the trainings may take longer
    add --go-on                            the trainings go on from where the run in the notebook's input stopped
    python kaggle_start.py --exam          only the exam, of the weights in the notebook's input, a run's saved output; goes on from the towns done in any input

The two trainings follow the same rules in different towns, so a gain has to show twice.
The NVIDIA key comes from the notebook's secret NVIDIA_API_KEY and goes only into the runs' environment.
"""
import os
import shutil
import subprocess as sp
import sys
import time
from pathlib import Path

HERE, OUT = Path(__file__).parent, Path("/kaggle/working")
BEGAN, TRAIN_MINUTES, ALL_MINUTES, LONG_MINUTES = time.time(), 465, 612, 660  # the exam takes about 135. Kaggle stops a version at 12 hours and may then lose its files

from kaggle_secrets import UserSecretsClient
key = UserSecretsClient().get_secret("NVIDIA_API_KEY")
sp.run([sys.executable, "-m", "pip", "install", "-q", "-U", "transformers", "peft", "bitsandbytes", "accelerate"], check=True, stderr=sp.DEVNULL)
for f in ("train.py", "exam.py"): sp.run([sys.executable, f, "--check"], cwd=HERE, check=True)  # with torch here, this also checks the weight change itself


def together(jobs, until):
    """One job on each GPU; shows their logs until both are over. A job that fails goes on from what it saved, five times at most.
    At `until` whatever still runs is stopped, so the version ends well and Kaggle keeps the files. True if both went well."""
    def left(): return int((until - time.time()) / 60)

    def start(name, again=False):
        # 18 a minute on each GPU: together under the 40 that users report. At 2 x 30 NVIDIA refused for hours on 25 and 27 Dec 2026
        gpu, what = list(jobs).index(name), jobs[name]
        env = {**os.environ, "NVIDIA_API_KEY": key, "CUDA_VISIBLE_DEVICES": str(gpu), "NVIDIA_PER_MINUTE": "18", "PYTHONUNBUFFERED": "1", "HF_HUB_DISABLE_PROGRESS_BARS": "1"}
        minutes = ["--minutes", str(left() - 20)] if what[0] == "train.py" else []  # room for a last short exam
        return sp.Popen([sys.executable, *map(str, what), *minutes], cwd=HERE, env=env, stdin=sp.DEVNULL, stdout=open(OUT / f"{name}.log", "a" if again else "w"), stderr=sp.STDOUT)
    runs, shown, tries = {}, dict.fromkeys(jobs, 0), dict.fromkeys(jobs, 0)
    for name in jobs:
        runs[name] = start(name)
        # one at a time: two loading together collided over a shared file and one died (23 Dec 2026)
        while runs[name].poll() is None and "model loaded" not in (OUT / f"{name}.log").read_text(errors="replace"): time.sleep(3)
    while True:
        for name, p in runs.items():
            if p.poll() and p.returncode != 3 and tries[name] < 5 and left() > 30:
                tries[name] += 1
                print(f"[{name}] RESTART {tries[name]} of 5 after exit code {p.returncode}", flush=True)
                time.sleep(120)  # long enough for most outages
                runs[name] = start(name, True)
        over = all(p.poll() is not None for p in runs.values())
        if not over and left() < 1:
            print("OUT OF TIME: stopping what still runs", flush=True)
            for p in runs.values(): p.kill()
            for p in runs.values(): p.wait()
            over = True
        for name in runs:
            lines = (OUT / f"{name}.log").read_text(errors="replace").splitlines()
            for l in lines[shown[name]:]: print(f"[{name}] {l[:400]}", flush=True)
            shown[name] = len(lines)
        if over: break
        time.sleep(10)
    print({name: p.returncode for name, p in runs.items()}, flush=True)
    return not any(p.returncode for p in runs.values())


def exam(saved, minutes):
    good = together({f"exam{h}": ["exam.py", "--half", h, "--saved", saved, "--out", OUT / "exam"] for h in (0, 1)}, BEGAN + 60 * minutes)
    sp.run([sys.executable, "exam.py", "--sum", OUT / "exam"], cwd=HERE)
    return good


if "--exam" in sys.argv:
    found = sorted(Path("/kaggle/input").rglob("learn-a/best/weights/atheon/adapter_model.safetensors"))
    if not found: sys.exit("No saved weights: add the output of the training run as an input of this notebook.")
    saved = found[0].parents[4]
    (OUT / "exam").mkdir(exist_ok=True)
    def done(f): return len(f.read_text(encoding="utf-8").splitlines())
    for name in ("half0.jsonl", "half1.jsonl"):  # an exam-only run saves no weights, so its newer exam files come in as a second input: the fullest count
        for f in sorted(Path("/kaggle/input").rglob("exam/" + name), key=done)[-1:]: shutil.copy(f, OUT / "exam"); print("goes on from", f, done(f), "done", flush=True)
    sys.exit(not exam(saved, 240))
rounds, alone = sys.argv[sys.argv.index("--rounds") + 1], "--train-only" in sys.argv
if "--go-on" in sys.argv:
    olds = {n: sorted(Path("/kaggle/input").rglob(f"learn-{n}/state.json")) for n in "ab"}
    if not all(olds.values()): sys.exit("Nothing to go on from: add the output of the stopped run as an input of this notebook.")
    for n, found in olds.items(): shutil.copytree(found[0].parent, OUT / f"learn-{n}"); print("goes on from", found[0].parent, flush=True)
good = together({f"learn-{n}": ["train.py", "--out", OUT / f"learn-{n}", "--rounds", rounds, "--first", first, "--no-final"] for n, first in (("a", 0), ("b", 1000))}, BEGAN + 60 * (LONG_MINUTES if alone else TRAIN_MINUTES))
if alone: sys.exit(not good)
if not all((OUT / f"learn-{n}" / "best" / "weights").exists() for n in "ab"): sys.exit("A training ended without weights to test, so there is no exam. What was saved is kept.")
sys.exit(not exam(OUT, ALL_MINUTES))
