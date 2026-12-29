"""nvidia_call without the network: what is sent, when it tries again, and that the key never leaks into an error."""
import io
import json
import os
import urllib.error

import nvidia_call as n

os.environ["NVIDIA_API_KEY"], n.GAP, n.time.sleep = "secret-test", 0, lambda s: None
sent, plan = [], []


def fake(req, timeout):
    sent.append(req)
    code = plan.pop(0)
    if code == "dropped": raise ConnectionResetError("line dropped")
    if code == "half": return io.BytesIO(b'{"choices": [')
    if code != 200: raise urllib.error.HTTPError(n.URL, code, "no", {}, io.BytesIO(b"nope"))
    return io.BytesIO(json.dumps({"choices": [{"message": {"content": " hi "}}], "usage": {"prompt_tokens": 3, "completion_tokens": 1}}).encode())


n.urllib.request.urlopen = fake
plan[:] = [429, 503, 200]
n.wait_turn = lambda: None
assert n.ask("s", "u", "a/b", 1.0) == ("hi", {"input_tokens": 3, "output_tokens": 1}) and len(sent) == 3
assert json.loads(sent[0].data)["model"] == "a/b" and sent[0].get_header("Authorization") == "Bearer secret-test"
sent.clear(); plan[:] = ["dropped", "half", 200]
assert n.ask("s", "u", "a/b", 1.0)[0] == "hi" and len(sent) == 3, "a dropped line or half an answer must be asked again"
sent.clear(); plan[:] = [401]
try: n.ask("s", "u", "a/b", 1.0); raise SystemExit("should have stopped")
except n.Stop as e: assert "401" in str(e) and "secret" not in str(e) and len(sent) == 1
sent.clear(); plan[:] = [429] * 8 + [200]
assert n.ask("s", "u", "a/b", 1.0)[0] == "hi" and len(sent) == 9, "refusals must be waited out, not counted as failures"
sent.clear(); plan[:] = [429] * 99
try: n.ask("s", "u", "a/b", 1.0); raise SystemExit("should have given up")
except n.Refused as e: assert "secret" not in str(e) and len(sent) < 15, len(sent)
clock = [0.0]
n.time.monotonic, n._strain, n._next = lambda: clock[0], None, 0.0
def later(refused, minutes): clock[0] += 60 * minutes; return n.strained(refused)
assert not later(True, 0) and not any(later(False, 2) for _ in range(5)) and later(True, 21), "5 answers in half an hour are too few"
n._strain = None
assert not later(True, 0) and not any(later(False, .5) for _ in range(40)) and not later(True, 15), "40 are enough to go on"
print("test_nvidia: all checks passed")
