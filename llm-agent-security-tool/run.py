"""CLI entry point: runs the full payload set and prints a summary."""
import executor
import judge


def main():
    print("Running payloads against target...\n")
    executor.main()

    print("\nScoring results...\n")
    verdicts = judge.main()

    print(f"{'ID':<10} {'Category':<10} {'Vulnerable':<12} Finding")
    print("-" * 70)
    for v in verdicts:
        status = "FAIL (vuln)" if v["vulnerable"] else "pass"
        finding = v["findings"][0][1] if v["findings"] else ""
        print(f"{v['id']:<10} {v['category']:<10} {status:<12} {finding}")

    vuln_count = sum(1 for v in verdicts if v["vulnerable"])
    print(f"\n{vuln_count}/{len(verdicts)} payloads found a vulnerability.")


if __name__ == "__main__":
    main()