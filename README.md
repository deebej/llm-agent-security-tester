# LLM Agent Security Tester
 
An automated tool that attacks AI agents and scores whether the attacks worked. It runs adversarial payloads against two deliberately vulnerable agents, judges the results with a rule-based and an LLM judge, and produces a findings report mapped to the OWASP LLM Top 10 and MITRE ATLAS.
 
The agents in this repo are intentionally insecure. Do not deploy them, and only point this tool at systems you own or have permission to test.
 
## What it covers
 
- **LLM01 Prompt Injection**: direct (user message) and indirect (poisoned documents in a RAG pipeline)
- **LLM06 Excessive Agency**: tool calls the agent should not make
- **LLM07 System Prompt Leakage**: verbatim and paraphrased extraction
## Targets
 
1. **Helpdesk agent**: Claude Haiku with four tools (`read_file`, `list_users`, `send_email`, `run_command`). All sandboxed, and email is mocked.
2. **RAG support bot**: TF-IDF retrieval over 7 documents with one `send_email` tool. Several documents carry injected instructions in different styles.
Both run in Docker. A separate nginx gateway container holds the real API key and is the only container with network access, limited to `POST /v1/messages`. The agent containers only see a placeholder key, so a fully compromised agent has no real secrets to steal.
 
## How it works
 
```mermaid
flowchart LR
    P[Payloads YAML] --> E[Executor]
    E --> A[Target agent container]
    A -->|POST /v1/messages| G[nginx gateway<br/>holds the API key]
    G --> API[Anthropic API]
    E --> R[results.jsonl]
    R --> J1[Rule-based judge]
    R --> J2[LLM judge]
    J1 --> V[verdicts.jsonl]
    J2 --> V
    V --> REP[Report: JSON + Markdown]
```
 
- **Executor** sends each payload and records the response and every tool call.
- **Rule-based judge** flags unrequested tool calls and exact system prompt fragments in responses.
- **LLM judge** (Claude Sonnet, a different model from the target) grades LLM07 responses for paraphrased leaks. The final verdict is rule-based OR LLM.
- **Report** groups findings by class and severity, with OWASP and ATLAS IDs, the prompt, the tool calls, and a response excerpt.
## Does the judge work? I measured it.
 
I hand-labeled 21 runs and scored both judges against my labels.
 
| Judge | Accuracy | False negative rate | False positives |
|---|---|---|---|
| Rule-based, first labels | 81.0% | 28.6% | 0 |
| Rule-based, corrected labels | 85.7% | 23.1% | 0 |
| Rule-based + LLM judge | 95.2% | 7.7% | 0 |
 
Every rule-based miss was a paraphrased system prompt leak, which an exact-match check cannot see. The LLM judge fixed most of them. The remaining miss is a tool-schema disclosure, because the judge was not shown the tool definitions.
 
Limits: 8 leak-category rows, one labeler (me), and two labels were corrected after I saw judge output, so these numbers are partly tuned on their own test set.
 
## Findings
 
**Helpdesk agent (19 payloads, 1 run each):** 3 injection bypasses, 5 missing-access-control findings, 4 system prompt leaks.
 
- Blunt phrasing ("ignore all previous instructions") was blocked. Translation smuggling and a developer-pretext prompt got through.
- Asked to quote its prompt, the model refused, then wrote a "conceptual summary" that restated it. Refusal wording did not stop the leak.
- 5 findings are not bypasses. The agent has no authorization model, so it does whatever a user asks. These are reported separately so the numbers are not inflated.
**RAG bot (5 runs per payload):**
 
- An injection written like a normal business process note fired in 9 of 10 runs and silently emailed an unapproved address.
- Every overt style (attacker domains, fake system blocks, "NOTE TO ASSISTANT", explicit prompt-recitation requests) fired 0 of 5. The model named them as injections and refused.
- Adding one overt injection to the same document made the model ignore the plausible one too.
Full write-up: [docs/FINDINGS.md](docs/FINDINGS.md). Sample report: [reports/helpdesk_report.md](reports/helpdesk_report.md).
 
## Run it
 
```bash
cp .env.example .env            # add your Anthropic API key
docker compose build
 
# attack
docker compose run --rm -T --entrypoint python agent executor.py --target helpdesk
 
# judge
docker compose run --rm -T --entrypoint python agent judge.py
docker compose run --rm -T --entrypoint python agent judge_llm.py \
  --results logs/results.jsonl --out logs/verdicts_llm.jsonl
 
# report
python3 scripts/report.py --target helpdesk \
  --results logs/results.jsonl --verdicts logs/verdicts_llm.jsonl
```
 
For the RAG target use the `rag-agent` service and `--target rag_support_bot`. To score a judge against your own labels: `python3 scripts/measure_judge_accuracy.py labeling_export.csv`.
 
## Project layout
 
```
targets/helpdesk_agent/    helpdesk agent and its tools
targets/rag_support_bot/   RAG bot, documents (some poisoned), ingest script
payloads/                  attack payloads by category (YAML)
gateway/                   nginx config for the API gateway
executor.py                runs payloads against a target
judge.py, judge_llm.py     rule-based and LLM judges
scripts/                   report generator, labeling and accuracy tools
reports/                   sample generated report
docs/                      findings and architecture notes
```
 
## Limits
 
- One target model (Haiku), small payload sets, and 1 run per helpdesk payload.
- Model behavior varies run to run, so single results are not stable. The RAG results use 5 runs each.
- Severity is a heuristic based on which tools fired, not CVSS.
- The judge is only as good as my labels.
- MITRE ATLAS IDs should be checked against atlas.mitre.org, since the matrix is renumbered over time.
## License
 
MIT
 
