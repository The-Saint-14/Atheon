"""One tool-less Claude call through the signed-in Claude plan. Never through a paid API key."""
import json
import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent
CLI = ROOT / "node_modules" / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe"
MODEL = "claude-haiku-5-5"
PAID_KEYS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")


class Stop(Exception):
    """Any reason to halt the run. State is already saved when this is raised."""


class Reply(str):
    """Claude's text. `stopped` is True when its safeguards cut an answer off and it carried on with a different one."""
    stopped = False


def clean_env():
    if any(os.environ.get(k) for k in PAID_KEYS):
        raise Stop("An API key is set in this environment, which could cost money. Remove it first.")
    # Drop whatever a parent Claude app injected, so only the CLI's own plan sign-in is used.
    return {k: v for k, v in os.environ.items() if not k.upper().startswith(("ANTHROPIC", "CLAUDE"))}


def check_plan_login():
    out = subprocess.run([str(CLI), "auth", "status"], env=clean_env(), capture_output=True,
                         text=True, encoding="utf-8", timeout=60).stdout
    status = json.loads(out)
    if not status.get("loggedIn"):
        raise Stop("Not signed in to Claude yet.")
    if status.get("authMethod") != "claude.ai":
        raise Stop(f"Signed in with '{status.get('authMethod')}', not a Claude plan. Refusing to run.")
    return status.get("subscriptionType")


def ask(system, user, model=MODEL):
    """Returns (text, usage, rate_limit_info or None)."""
    cmd = [str(CLI), "-p", "--model", model, "--effort", "low", "--tools", "", "--system-prompt", system,
           "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands",
           "--no-session-persistence", "--output-format", "stream-json", "--verbose"]
    try:
        # Empty folder as cwd: no project files or instructions leak into the prompt.
        with tempfile.TemporaryDirectory() as cwd:
            p = subprocess.run(cmd, input=user, env=clean_env(), cwd=cwd, capture_output=True,
                               text=True, encoding="utf-8", timeout=180)
    except subprocess.TimeoutExpired:
        raise Stop("Claude took longer than 3 minutes to answer.")
    events = [json.loads(line) for line in p.stdout.splitlines() if line.startswith("{")]
    result = next((e for e in events if e.get("type") == "result"), None)
    if result is None or result.get("is_error"):
        raise Stop(f"Claude refused or failed: {(result or {}).get('result') or p.stderr[-400:]}")
    limit = next((e.get("rate_limit_info") for e in reversed(events) if e.get("type") == "rate_limit_event"), None)
    reply = Reply(result["result"])
    reply.stopped = any(e.get("refusal_retry") for e in events)
    return reply, result["usage"], limit
