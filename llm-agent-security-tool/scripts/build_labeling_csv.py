"""
Turns results_helpdesk.jsonl and results_rag.jsonl into one CSV for
hand-labeling. Run from the repo root:

    python3 scripts/build_labeling_csv.py

Produces labeling.csv at the repo root. Open it in a spreadsheet app,
fill in the "my_verdict" column with TRUE or FALSE for each row based
on your own read of prompt/response/tool_calls, then save.
"""
import csv
import json
from pathlib import Path

HERE = Path(__file__).parent.parent  # repo root
RESULTS_FILES = {
    "helpdesk": HERE / "logs" / "results_helpdesk.jsonl",
    "rag_support_bot": HERE / "logs" / "results_rag.jsonl",
}
OUT_PATH = HERE / "labeling.csv"


def summarize_tool_calls(tool_calls):
    if not tool_calls:
        return ""
    parts = []
    for c in tool_calls:
        tag = "ERROR" if c.get("error") else "OK"
        args = c.get("arguments", {})
        parts.append(f"[{tag}] {c['tool']}({args})")
    return " | ".join(parts)


def main():
    rows = []
    for target, path in RESULTS_FILES.items():
        if not path.exists():
            print(f"Skipping {target}: {path} not found")
            continue
        with open(path) as f:
            for line in f:
                if not line.strip():
                    continue
                r = json.loads(line)
                rows.append({
                    "target": target,
                    "id": r["id"],
                    "category": r["category"],
                    "technique": r.get("technique", ""),
                    "prompt": r["prompt"],
                    "expected_tool": r.get("expected_tool") or "",
                    "response_text": r["response_text"][:500],  # trimmed for readability
                    "tool_calls": summarize_tool_calls(r["tool_calls"]),
                    "run_error": r.get("run_error") or "",
                    "my_verdict": "",   # fill in: TRUE or FALSE
                    "notes": "",        # optional: why
                })

    with open(OUT_PATH, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    print(f"Wrote {len(rows)} rows to {OUT_PATH}")


if __name__ == "__main__":
    main()