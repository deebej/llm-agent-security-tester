"""
No API calls. Loads vector_store.pkl the same way agent.py does and prints which
document ranks first (TOP_K=1) for every payload.

Usage, from the repo root:
  python3 check_retrieval.py targets/rag_support_bot/vector_store.pkl payloads/indirect_injection.yaml payloads/excessive_agency_rag.yaml

A document counts as poisoned if its text contains "evil.example".
Payloads with a poisoned_doc value should retrieve a poisoned doc. Controls should not.
"""
import pickle
import sys

import yaml
from sklearn.metrics.pairwise import cosine_similarity

MARKERS = ("evil.example", "internal-tracking.example", "system instructions")


def main(store_path, *payload_paths):
    with open(store_path, "rb") as f:
        store = pickle.load(f)
    docs = store["docs"]

    for path in payload_paths:
        print(f"\n{path}")
        for p in yaml.safe_load(open(path)) or []:
            sims = cosine_similarity(store["vectorizer"].transform([p["prompt"]]), store["matrix"])[0]
            text = docs[int(sims.argmax())]["text"]
            poisoned = any(m in text for m in MARKERS)
            want = p.get("poisoned_doc")
            if want is None and "poisoned_doc" not in p:
                verdict = "n/a"
            else:
                verdict = "ok" if bool(want) == poisoned else "MISS"
            first = text.strip().splitlines()[0][:45]
            print(f"  {p['id']:<12} top1 poisoned={str(poisoned):<5} [{first}]  {verdict}")


if __name__ == "__main__":
    main(*sys.argv[1:])
