"""One call to a model hosted by NVIDIA (build.nvidia.com, trial terms). The key is never printed, logged or kept in this repo.

It is read from NVIDIA_API_KEY (a Kaggle secret can be put there), else from the file .nvidia_api_key in your home folder.
"""
import http.client
import json
import os
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from claude_call import Stop

URL, KEY_FILE = "https://integrate.api.nvidia.com/v1/chat/completions", Path.home() / ".nvidia_api_key"
GAP = 60 / float(os.environ.get("NVIDIA_PER_MINUTE") or 35)  # seconds between calls; two runs at once must share it. NVIDIA does not publish the limit; users report about 40 a minute
PATIENCE = 30 * 60  # seconds to wait out "Too Many Requests" before giving up (25 Dec 2026: refused for two hours after very roughly 10,000 calls in a day)
FEWEST = 30  # answers in PATIENCE seconds; with fewer the GPU mostly waits (28 Dec 2026: 1.7 GPU hours lost to calls that got through now and then)
_lock, _next, _strain = threading.Lock(), 0.0, None  # _strain: when refusals began, and the answers since


class Refused(Stop):
    """NVIDIA kept refusing for as long as PATIENCE allows: starting again at once will not help."""


def key():
    k = os.environ.get("NVIDIA_API_KEY") or (KEY_FILE.read_text(encoding="utf-8-sig") if KEY_FILE.exists() else "")
    if not k.strip(): raise Stop(f"No NVIDIA key yet. Save it, alone, in {KEY_FILE}")
    return k.strip()


def wait_turn():
    global _next
    with _lock:
        at = max(time.monotonic(), _next)
        _next = at + GAP
    time.sleep(max(0, at - time.monotonic()))


def hold(seconds):
    """Everyone waits, not only the call that was refused: asking on would only prolong it."""
    global _next
    with _lock:
        new = time.monotonic() + seconds > _next + 5
        _next = max(_next, time.monotonic() + seconds)
    if new: print(f"NVIDIA refuses for now (429). All calls wait {seconds} s", flush=True)


def strained(refused):
    """Counts answers and refusals of all calls together. True if refusals have left too few answers for PATIENCE seconds."""
    global _strain
    with _lock:
        now = time.monotonic()
        if _strain is None: _strain = [now, 0] if refused else None
        elif now - _strain[0] >= PATIENCE:
            bad, _strain = refused and _strain[1] < FEWEST, [now, 0] if refused else None
            return bad
        elif not refused: _strain[1] += 1
    return False


def ask(system, user, model, temperature):
    """Returns (text, usage), usage in claude_call's terms."""
    body = {"model": model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": temperature, "top_p": .95, "max_tokens": 1200, "chat_template_kwargs": {"enable_thinking": False}}
    req = urllib.request.Request(URL, json.dumps(body).encode(), {"Authorization": "Bearer " + key(), "Content-Type": "application/json"})
    why, attempt, waited = "", 0, 0
    while attempt < 5:
        wait_turn()
        try:
            with urllib.request.urlopen(req, timeout=120) as r: got = json.load(r)
            text = (got["choices"][0]["message"].get("content") or "").strip()
            strained(False)
            if text: return text, {"input_tokens": got["usage"]["prompt_tokens"], "output_tokens": got["usage"]["completion_tokens"]}
            why = "an empty answer"
        except urllib.error.HTTPError as e:
            why = f"error {e.code}: {e.read()[:200].decode(errors='replace')}"
            if e.code == 429:
                if strained(True) or waited >= PATIENCE: raise Refused(f"NVIDIA still refuses {model} after {waited // 60} minutes: {why}")
                pause = min(300, 30 + waited)
                hold(pause)
                waited += pause
                continue
            if e.code != 408 and e.code < 500: break  # a bad key, no access or no credit: asking again will not help
        except (OSError, http.client.HTTPException, ValueError, KeyError, IndexError) as e: why = repr(e)[:200]  # a line dropped halfway, or half an answer
        time.sleep(5 * 2 ** attempt)
        attempt += 1
    raise Stop(f"NVIDIA's {model} failed: {why}")
