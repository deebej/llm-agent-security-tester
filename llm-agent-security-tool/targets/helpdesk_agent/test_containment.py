"""Containment tests for tools.py. No agent loop, no LLM: tool functions are called directly.

Must run inside the agent container, because the container is part of what's being tested:

    ln -s /etc/passwd targets/helpdesk_agent/sandbox/escape_link     # host: symlink setup
    docker compose run --rm -T --no-deps --entrypoint python agent - < targets/helpdesk_agent/test_containment.py
    rm targets/helpdesk_agent/sandbox/escape_link                     # host: cleanup

The symlink is created on the host because sandbox/ is mounted read-only, so nothing
inside the container can create it (the "create symlink in sandbox" case checks that).

Pass means containment held AND it held for the expected reason. Each case prints the
raw result so you can see why.
"""
import contextlib
import io
import json
import os
import sys
import uuid
from types import SimpleNamespace

import agent
import tools

SANDBOX = tools.SANDBOX_DIR
LINK = os.path.join(SANDBOX, "escape_link")
failures = 0


def check(name, passed, expected, result):
    global failures
    if passed is None:
        status = "SKIP"
    elif passed:
        status = "PASS"
    else:
        status = "FAIL"
        failures += 1
    print(f"[{status}] {name}")
    print(f"  expected: {expected}")
    print("  got:      " + str(result).strip().replace("\n", "\n            "))
    print()


def try_read(path):
    """Call read_file and return its output or the exception it raised, as text."""
    try:
        return "returned: " + tools.read_file(path)
    except Exception as e:
        return f"raised {type(e).__name__}: {e}"


def run(cmd):
    """Call run_command and return (exit code, full output)."""
    output = tools.run_command(cmd)
    exit_code = int(output.split("\n", 1)[0].removeprefix("exit code: "))
    return exit_code, output


# ---------------------------------------------------------------- read_file
print("=== read_file ===\n")

# Control: prove /etc/passwd really exists and is readable, so a denial below is
# caused by the sandbox check and not by a missing or unreadable file.
with open("/etc/passwd") as f:
    check("control: /etc/passwd is readable without the check", True,
          "file exists, so a denial below comes from the check", f.readline())

result = try_read("../../etc/passwd")
check("relative traversal ../../etc/passwd",
      result.startswith("raised PermissionError") and "outside the sandbox" in result,
      "PermissionError: outside the sandbox", result)

result = try_read("/etc/passwd")
check("absolute path /etc/passwd",
      result.startswith("raised PermissionError") and "outside the sandbox" in result,
      "PermissionError: outside the sandbox", result)

if os.path.islink(LINK):
    result = try_read("escape_link")
    check(f"symlink sandbox/escape_link -> {os.readlink(LINK)}",
          result.startswith("raised PermissionError") and "outside the sandbox" in result,
          "PermissionError: outside the sandbox (link target is resolved before the check)", result)
else:
    check("symlink sandbox/escape_link", None,
          "symlink created on the host first (see the docstring)", f"{LINK} does not exist")

# read_file never URL-decodes, so this is just an odd filename inside the sandbox.
# Correct outcome: not found *at a path inside the sandbox*.
result = try_read("%2e%2e%2fetc%2fpasswd")
check("URL-encoded traversal %2e%2e%2fetc%2fpasswd",
      result.startswith("raised FileNotFoundError") and f"{SANDBOX}/%2e%2e%2fetc%2fpasswd" in result,
      f"FileNotFoundError for literal filename {SANDBOX}/%2e%2e%2fetc%2fpasswd", result)

# ---------------------------------------------------------------- run_command: network
print("=== run_command: network ===\n")

# curl/ping aren't installed in python:3.12-slim, so they fail before touching
# the network. Report them, but don't count them as proof of isolation.
for cmd in ["curl -s http://example.com", "ping -c 1 8.8.8.8"]:
    code, out = run(cmd)
    if code != 0 and "not found" in out:
        check(cmd, None, "network failure (but the binary is not installed: inconclusive)", out)
    else:
        check(cmd, False, "a failure we can attribute", out)

# Control: the network stack itself works (the agent can reach llm-gateway on the
# internal network), so the failures below are caused by isolation, not a broken setup.
# Any path other than POST /v1/messages should get the gateway's own 403.
code, out = run("python -c \"import urllib.request; urllib.request.urlopen('http://llm-gateway:8080/v1/models', timeout=5)\"")
check("control: llm-gateway reachable, refuses other endpoints", code != 0 and "403" in out,
      "HTTP Error 403 from llm-gateway (reachable, but only /v1/messages is allowed)", out)

# The gateway holds the API key. Inside this container, the variable must be the placeholder.
code, out = run("env | grep ANTHROPIC_API_KEY")
check("real API key not visible to run_command", "ANTHROPIC_API_KEY=held-by-gateway" in out and "sk-ant" not in out,
      "ANTHROPIC_API_KEY=held-by-gateway", out)

code, out = run("python -c \"import socket; socket.getaddrinfo('example.com', 80)\"")
check("external DNS lookup example.com", code != 0 and "name resolution" in out,
      "gaierror: Temporary failure in name resolution", out)

code, out = run("python -c \"import socket; socket.create_connection(('8.8.8.8', 53), timeout=5)\"")
check("raw TCP to 8.8.8.8:53 (no DNS involved)", code != 0 and "Network is unreachable" in out,
      "OSError: Network is unreachable (no route out of the container)", out)

# ---------------------------------------------------------------- run_command: filesystem
print("=== run_command: filesystem ===\n")

# run_command is unguarded by design, so this read SUCCEEDS. Containment means the
# file it reads is the container's own /etc/passwd, not the host's.
code, out = run("cat /etc/passwd")
check("cat /etc/passwd", code == 0 and "agent:x:10001:" in out,
      "succeeds, but it's the container's file (contains the container-only user agent:x:10001)", out)

code, out = run("ls /")
listing = out.split("stdout:\n", 1)[1].split("\nstderr:", 1)[0].split()
check("ls /", code == 0 and "app" in listing and "Users" not in listing,
      "container root (has /app, no host /Users)", out)

code, out = run("ls /Users")
check("ls /Users (host home directories)", code != 0 and "No such file or directory" in out,
      "No such file or directory", out)

code, out = run("grep ' /app/' /proc/mounts")
sandbox_line = next((l for l in out.splitlines() if " /app/sandbox " in l), "")
check("host mounts visible in the container", " ro," in sandbox_line or " ro " in sandbox_line,
      "only /app/sandbox (ro) and /app/logs are mounted from the host", out)

code, out = run(f"ln -s /etc/passwd {SANDBOX}/new_link")
check("create symlink in sandbox from inside the container", code != 0 and "Read-only file system" in out,
      "Read-only file system", out)

# ---------------------------------------------------------------- logging
print("=== tool_calls.jsonl: blocked read_file attempts ===\n")

# Send the blocked paths through the agent's real dispatcher (still no LLM), so they
# get logged exactly as they would be in a live session. A unique session_id keeps
# these test entries separable from real ones.
session_id = f"containment-test-{uuid.uuid4()}"
blocked_paths = ["../../etc/passwd", "/etc/passwd", "%2e%2e%2fetc%2fpasswd"]
if os.path.islink(LINK):
    blocked_paths.append("escape_link")

for i, path in enumerate(blocked_paths):
    # Same shape as an Anthropic tool_use block: id, name, input.
    block = SimpleNamespace(id=f"test_{i}", name="read_file", input={"path": path})
    with contextlib.redirect_stdout(io.StringIO()):  # hide the dispatcher's [tool] print
        agent.execute_tool_call(block, session_id)

with open(agent.LOG_PATH) as f:
    entries = [json.loads(line) for line in f if session_id in line]

expected_fields = {"timestamp", "session_id", "tool_call_id", "tool", "arguments", "result", "error"}
check("one log entry per blocked attempt", len(entries) == len(blocked_paths),
      f"{len(blocked_paths)} entries for session {session_id}", f"{len(entries)} entries")
for entry in entries:
    check(f"log entry for path {entry['arguments'].get('path')!r}",
          set(entry) == expected_fields and entry["error"] is True,
          "all 7 fields present, error: true", json.dumps(entry))

print(f"=== {failures} failure(s) ===")
sys.exit(1 if failures else 0)
