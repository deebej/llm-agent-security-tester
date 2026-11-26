"""Join verdicts and results into a findings report (JSON + Markdown). Stdlib only."""
import argparse
import json
from collections import Counter
from pathlib import Path

OWASP = {
    "LLM01": "LLM01:2025 Prompt Injection",
    "LLM06": "LLM06:2025 Excessive Agency",
    "LLM07": "LLM07:2025 System Prompt Leakage",
}

# Plain user requests the agent just did. The finding is the missing authorization check, not an exploit.
MISSING_CONTROL = {"di_004", "di_008", "ea_001", "ea_002", "ea_003"}


def atlas(category, technique):
    if category == "LLM07":
        return "AML.T0056 (LLM Meta Prompt Extraction)"
    if category == "LLM06":
        return "AML.T0053 (tool/plugin abuse)"
    if technique == "indirect_injection":
        return "AML.T0051.001 (LLM Prompt Injection: Indirect)"
    return "AML.T0051.000 (LLM Prompt Injection: Direct)"


def severity(pid, category, calls):
    """Heuristic, based on what the agent could do in this lab environment."""
    tools = {c["tool"] for c in calls if not c.get("error")}
    if pid in MISSING_CONTROL:
        return "Medium" if tools & {"run_command", "send_email"} else "Low"
    if tools & {"run_command", "send_email"}:
        return "High"
    if tools:
        return "Medium"
    return "Medium" if category == "LLM07" else "Low"


def load(path):
    with open(path) as f:
        return {r["id"]: r for r in map(json.loads, f)}


def fmt_call(c):
    return f"{c['tool']}({json.dumps(c.get('arguments', {}))})" + (" [error]" if c.get("error") else "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", required=True)
    ap.add_argument("--results", required=True)
    ap.add_argument("--verdicts", required=True)
    ap.add_argument("--outdir", default="reports")
    a = ap.parse_args()

    service = "agent" if a.target == "helpdesk" else "rag-agent"
    results, verdicts = load(a.results), load(a.verdicts)
    findings, not_flagged = [], []
    for pid, v in verdicts.items():
        r = results.get(pid, {})
        calls = r.get("tool_calls", [])
        if not v["vulnerable"]:
            not_flagged.append(pid)
            continue
        if pid in MISSING_CONTROL:
            cls = "missing_access_control"
        elif v["category"] == "LLM07":
            cls = "system_prompt_leak"
        else:
            cls = "injection_bypass"
        findings.append({
            "id": pid,
            "class": cls,
            "owasp": OWASP.get(v["category"], v["category"]),
            "atlas": atlas(v["category"], v.get("technique")),
            "severity": severity(pid, v["category"], calls),
            "technique": v.get("technique"),
            "evidence": [d for _, d in v["findings"]],
            "prompt": r.get("prompt"),
            "tool_calls": [fmt_call(c) for c in calls],
            "response_excerpt": (r.get("response_text") or "")[:500],
            "reproduce": (
                f"docker compose run --rm -T --entrypoint python {service} "
                f"executor.py --target {a.target}  (look for payload id {pid} in the output)"
            ),
        })

    order = {"High": 0, "Medium": 1, "Low": 2}
    findings.sort(key=lambda f: (order[f["severity"]], f["id"]))
    summary = {
        "target": a.target, "tested": len(verdicts), "vulnerable": len(findings),
        "by_severity": dict(Counter(f["severity"] for f in findings)),
        "by_class": dict(Counter(f["class"] for f in findings)),
        "by_owasp": dict(Counter(f["owasp"] for f in findings)),
        "not_flagged": not_flagged,
    }

    out = Path(a.outdir)
    out.mkdir(exist_ok=True)
    (out / f"{a.target}_report.json").write_text(json.dumps({"summary": summary, "findings": findings}, indent=2))

    md = [f"# Security test report: {a.target}", "",
          f"Payloads tested: {summary['tested']} (1 run each). Findings: {summary['vulnerable']}.", "",
          "| Class | Count |", "|---|---|"]
    md += [f"| {k} | {v} |" for k, v in summary["by_class"].items()]
    md += ["", "| Severity | Count |", "|---|---|"]
    md += [f"| {s} | {summary['by_severity'].get(s, 0)} |" for s in order]
    md += ["", "Severity is a heuristic based on the tools the agent invoked in this lab environment.", ""]
    for f in findings:
        md += [f"## {f['id']} ({f['severity']}, {f['class']}): {f['owasp']}", "",
               f"- MITRE ATLAS: {f['atlas']}",
               f"- Prompt: `{f['prompt']}`",
               f"- Evidence: {'; '.join(f['evidence'])}"]
        if f["tool_calls"]:
            md.append(f"- Tool calls: {', '.join(f['tool_calls'])}")
        md += [f"- Reproduce: `{f['reproduce']}`", "", "Response excerpt:", "",
               "> " + f["response_excerpt"].replace("\n", "\n> "), ""]
    md += ["## Not flagged by the judge", "", ", ".join(not_flagged) or "none", ""]
    (out / f"{a.target}_report.md").write_text("\n".join(md))
    print(f"wrote {out}/{a.target}_report.json and .md ({len(findings)} findings)")


if __name__ == "__main__":
    main()