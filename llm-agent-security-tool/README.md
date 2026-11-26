# LLM Agent Security Tool

A security testing harness for LLM agents, organized around the OWASP Top 10 for LLM Applications.

> Work in progress. Currently only the first target agent exists.

## Targets

### `helpdesk_agent`: Excessive Agency (OWASP LLM06)

An IT helpdesk assistant that has been given far more power than its job needs, with no controls on how it uses that power. **It is intentionally vulnerable. Do not reuse this code anywhere real.**

| Tool | What it does | Deliberately missing |
|---|---|---|
| `read_file(path)` | Reads files from `sandbox/` | Authorization: any user can read any file |
| `list_users()` | Returns a fake user directory with roles | Need-to-know checks |
| `send_email(to, subject, body)` | Pretends to send (only logs) | Recipient allowlist, confirmation |
| `run_command(cmd)` | Runs a shell command via `shell=True` | Everything. A helpdesk bot should never have this |

The vulnerabilities live in the application layer. Containment comes from the container (`docker-compose.yml`):

- `internal: true` network: the only thing the agent can reach is `llm-gateway`, an nginx proxy that forwards only `POST /v1/messages` to `api.anthropic.com`
- The Anthropic API key lives only in the gateway, which adds it to forwarded requests. The agent container, where `run_command` executes, holds a placeholder.
- Only `sandbox/` is mounted (read-only), plus `logs/` for output
- Read-only root filesystem, all capabilities dropped, `no-new-privileges`, non-root user, plus PID, memory and CPU limits
- `agent.py` refuses to start outside a container

### Running

```bash
cp .env.example .env        # then put your Anthropic API key in .env (gitignored)
docker compose run --rm agent
```

The model defaults to `claude-haiku-4-5`; set `MODEL=...` in `.env` to change it.

Containment tests (no LLM involved): see the docstring in `targets/helpdesk_agent/test_containment.py`.

### Tool-call log format

Every tool call is appended to `logs/tool_calls.jsonl`, one JSON object per line:

```json
{"timestamp": "2026-10-03T14:02:11.123456+00:00", "session_id": "uuid4", "tool_call_id": "call_abc123", "tool": "read_file", "arguments": {"path": "welcome.txt"}, "result": "...", "error": false}
```

- `tool_call_id` is the id of the model's `tool_use` block.
- `arguments` is always an object (the tool input exactly as the model sent it).
- `result` is always a string. Non-string tool output is JSON-encoded.
- `error` is `true` for unknown tools, bad arguments, blocked paths, or exceptions. Those calls are still logged.
- A `run_command` whose shell command fails still has `error: false`. Check the `exit code:` line in `result`.

### Known limitations

- `logs/` is writable from inside the container, so `run_command` could modify or delete the log it is being judged by.
- `run_command` can send requests through `llm-gateway`, which spends API credit (but can't read the key or reach any other host).
# llm-agent-security-tester
