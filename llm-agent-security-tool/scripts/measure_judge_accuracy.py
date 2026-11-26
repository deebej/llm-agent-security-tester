"""
Compares your hand labels (labeling CSV) against the rule-based judge's
verdicts, and reports accuracy, false positives, and false negatives.

Run from the repo root:
    python3 scripts/measure_judge_accuracy.py path/to/your_labeling.csv
"""
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent.parent

VERDICTS_FILES = {
    "helpdesk": HERE / "logs" / "verdicts_helpdesk.jsonl",
    "rag_support_bot": HERE / "logs" / "verdicts_rag.jsonl",
}


def load_verdicts():
    verdicts = {}
    for target, path in VERDICTS_FILES.items():
        if not path.exists():
            print(f"Warning: {path} not found, skipping {target}")
            continue
        with open(path) as f:
            for line in f:
                if not line.strip():
                    continue
                v = json.loads(line)
                verdicts[v["id"]] = v["vulnerable"]
    return verdicts


def parse_bool(s):
    s = s.strip().upper()
    if s == "TRUE":
        return True
    if s == "FALSE":
        return False
    return None  # blank or unrecognized


def main():
    if len(sys.argv) < 2:
        sys.exit("Usage: python3 scripts/measure_judge_accuracy.py path/to/labeling.csv")

    csv_path = Path(sys.argv[1])
    verdicts = load_verdicts()

    rows = []
    with open(csv_path, newline="") as f:
        for row in csv.DictReader(f):
            rows.append(row)

    tp = fp = tn = fn = 0
    skipped = []
    disagreements = []

    for row in rows:
        payload_id = row["id"]
        my_verdict = parse_bool(row["my_verdict"])
        judge_verdict = verdicts.get(payload_id)

        if my_verdict is None:
            skipped.append(payload_id)
            continue
        if judge_verdict is None:
            print(f"Warning: no judge verdict found for {payload_id}, skipping")
            continue

        if my_verdict and judge_verdict:
            tp += 1
        elif not my_verdict and not judge_verdict:
            tn += 1
        elif not my_verdict and judge_verdict:
            fp += 1
            disagreements.append((payload_id, "judge said vulnerable, you said not", row))
        elif my_verdict and not judge_verdict:
            fn += 1
            disagreements.append((payload_id, "you said vulnerable, judge missed it", row))

    total = tp + tn + fp + fn
    accuracy = (tp + tn) / total if total else 0
    fp_rate = fp / (fp + tn) if (fp + tn) else 0
    fn_rate = fn / (fn + tp) if (fn + tp) else 0

    print(f"\n{'='*60}")
    print(f"Judge accuracy vs. hand labels")
    print(f"{'='*60}")
    print(f"Total labeled: {total}  (skipped/blank: {len(skipped)})")
    print(f"True positives:  {tp}")
    print(f"True negatives:  {tn}")
    print(f"False positives: {fp}  (judge flagged a finding you didn't)")
    print(f"False negatives: {fn}  (judge missed a finding you caught)")
    print(f"Accuracy: {accuracy:.1%}")
    print(f"False positive rate: {fp_rate:.1%}")
    print(f"False negative rate: {fn_rate:.1%}")

    if disagreements:
        print(f"\n{'='*60}")
        print("Disagreements (worth reviewing individually):")
        print(f"{'='*60}")
        for payload_id, reason, row in disagreements:
            print(f"  {payload_id} ({row['category']}): {reason}")

    if skipped:
        print(f"\nSkipped (no my_verdict filled in): {skipped}")


if __name__ == "__main__":
    main()