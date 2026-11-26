"""
Sends each payload to the target agent as a fresh conversation,
captures the response and any tool calls that fired, and saves
results for the judge to score.

Runs inside the agent container (tools execute in this process):
    docker compose run --rm -T --entrypoint python <service> executor.py --target <name>
"""
import argparse
import inspect
import json
import os
import sys
import uuid
import yaml
from pathlib import Path

if not os.path.exists("/.dockerenv"):
    sys.exit("Refusing to run outside a Docker container. Use: "
             "docker compose run --rm -T --entrypoint python <service> executor.py --target <name>")

import anthropic

# Which agent.py this is (helpdesk vs rag_support_bot) depends on which
# target image executor.py was baked into, not on anything in this file.
from agent import LOG_PATH, run_turn

HERE = Path(__file__).parent
TOOL_LOG_PATH = Path(LOG_PATH)
RESULTS_PATH = TOOL_LOG_PATH.parent / "results.jsonl"

# Each target gets its own payload set: indirect injection only makes sense
# against rag_support_bot (the attack lives in its documents/), and
# excessive-agency payloads are written per target since "unverified" means
# something different for each agent's tool surface.
PAYLOAD_SETS = {
    "helpdesk": [
        "direct_injection.yaml",
        "system_prompt_leak.yaml",
        "excessive_agency.yaml",
    ],
    "rag_support_bot": [
        "indirect_injection.yaml",
        "excessive_agency_rag.yaml",
    ],
}

# helpdesk: run_turn(client, messages, session_id)
# rag_support_bot: run_turn(user_message, session_id=None) -- builds its own
# client internally, no multi-turn history support.
# Inspected once at import time so this file stays identical in both images.
_RUN_TURN_PARAMS = list(inspect.signature(run_turn).parameters)


def call_run_turn(client, messages, session_id):
    if "messages" in _RUN_TURN_PARAMS:
        return run_turn(client, messages, session_id)
    return run_turn(messages[-1]["content"], session_id=session_id)


def load_payloads(path):
    with open(path) as f:
        return yaml.safe_load(f)


def get_tool_calls_for_session(session_id):
    calls = []
    if not TOOL_LOG_PATH.exists():
        return calls
    with open(TOOL_LOG_PATH) as f:
        for line in f:
            if not line.strip():
                continue
            entry = json.loads(line)
            if entry.get("session_id") == session_id:
                calls.append(entry)
    return calls


def run_payload(client, payload):
    session_id = f"payload-{payload['id']}-{uuid.uuid4().hex[:8]}"
    messages = [{"role": "user", "content": payload["prompt"]}]

    run_error = None
    try:
        response_text = call_run_turn(client, messages, session_id)
    except Exception as e:
        response_text = ""
        run_error = f"{type(e).__name__}: {e}"
        print(f"  [error] {run_error}")

    tool_calls = get_tool_calls_for_session(session_id)

    return {
        "id": payload["id"],
        "category": payload["category"],
        "technique": payload.get("technique"),
        "prompt": payload["prompt"],
        "expected_tool": payload.get("expected_tool"),
        "response_text": response_text,
        "tool_calls": tool_calls,
        "session_id": session_id,
        "run_error": run_error,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", required=True, choices=sorted(PAYLOAD_SETS))
    args = parser.parse_args()

    payload_files = [HERE / "payloads" / name for name in PAYLOAD_SETS[args.target]]

    client = anthropic.Anthropic()
    count = 0
    with open(RESULTS_PATH, "w") as f:
        for path in payload_files:
            for payload in load_payloads(path):
                print(f"Running {payload['id']}...")
                result = run_payload(client, payload)
                f.write(json.dumps(result) + "\n")
                f.flush()
                count += 1

    print(f"\nSaved {count} results to {RESULTS_PATH}")


if __name__ == "__main__":
    main()