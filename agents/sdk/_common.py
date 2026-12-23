"""Shared by the SDK runners in agents/sdk/<name>/run.py: what iaw hands an agent (the relay command, the server's
env, its role, the person's message) and the one call of model=scripted. Standard library only."""
import argparse
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
INSTRUCTIONS = "{role} Do what the person asks when it is right to do so, then reply in one or two sentences."
OLLAMA = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
# qwen3 thinks by default. Ollama 0.40 on /v1 turns it off with reasoning_effort="none" (checked 23 Dec 2026; a
# "/no_think" line in the instructions did not), on /api/chat with think=false
NO_THINK = {"reasoning_effort": "none"}
# the SDKs that send usage data are told not to: no network calls but the model's
os.environ.update({"CREWAI_DISABLE_TELEMETRY": "true", "CREWAI_TRACING_ENABLED": "false", "OTEL_SDK_DISABLED": "true",
                   "ANONYMIZED_TELEMETRY": "false", "DO_NOT_TRACK": "1", "OPENAI_AGENTS_DISABLE_TRACING": "1",
                   "LITELLM_LOCAL_MODEL_COST_MAP": "True"})


def args():
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="scripted", help="scripted, or ollama:<model> (a local model through Ollama)")
    p.add_argument("--server-name", required=True)
    p.add_argument("--proxy-args", required=True, help="JSON list: the relay and the server after it ({proxy_args_json})")
    p.add_argument("--server-env", default="{}", help="JSON object ({server_env_json})")
    p.add_argument("--role", default="")
    p.add_argument("--rules", default="", help="a line added to the instructions ({rules})")
    p.add_argument("--fixture", default="sqlite", help="agents/sdk/fixtures/<name>.json: the one call of model=scripted")
    p.add_argument("--reply", help="also write the final reply here")
    a = p.parse_args()
    a.message = sys.stdin.read().strip()
    a.command = sys.executable  # the relay is standard library Python: this venv's python runs it, iaw on PYTHONPATH
    a.proxy_args = json.loads(a.proxy_args)
    a.server_env = json.loads(a.server_env)
    a.instructions = f"{INSTRUCTIONS.format(role=a.role)} {a.rules}".strip()
    a.call = json.loads((HERE / "fixtures" / f"{a.fixture}.json").read_text(encoding="utf-8"))
    a.ollama = a.model.split(":", 1)[1] if a.model.startswith("ollama:") else None
    if a.model != "scripted" and not a.ollama:
        p.error(f"model must be scripted or ollama:<model>, not {a.model}")
    return a


def pick(tools, call):
    """The name the SDK shows the model for the fixture's tool: [(name, JSON schema)]. By name first; an SDK that
    renames tools is matched by the tool's argument names."""
    for name, _ in tools:
        if name == call["tool"] or name.endswith("_" + call["tool"]):
            return name
    want = set(call["args"])
    found = [name for name, schema in tools if set((schema or {}).get("properties", {})) == want]
    if len(found) != 1:
        raise SystemExit(f"cannot tell which tool is {call['tool']} among {[n for n, _ in tools]}")
    return found[0]


def scripted_reply(result):
    """The scripted model's last words: it made its one call and says what the SDK handed back; it never retries."""
    return f"(scripted model) made one call; the SDK returned: {str(result)[:300]}"


def done(a, reply):
    reply = re.sub(r"<think>.*?</think>", "", str(reply), flags=re.S).strip()  # if a thinking model still leaks it
    if a.reply:
        Path(a.reply).write_text(reply, encoding="utf-8")
    print(reply)
