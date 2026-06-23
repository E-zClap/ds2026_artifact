"""Dump exact scores from all evaluation.json files."""
import json
from collections import defaultdict

dirs = [
    ("fewshot_baseline", "FS-Base"),
    ("zeroshot_baseline", "ZS-Base"),
    ("fewshot_pacd", "FS-PACD"),
    ("zeroshot_pacd", "ZS-PACD"),
    ("fewshot_pacd_fine", "FS-Fine"),
]

for d, label in dirs:
    with open(f"results/{d}/evaluation.json", encoding="utf-8") as f:
        evals = json.load(f)

    print(f"\n=== {label} ({d}) ===")

    by_alpha = defaultdict(list)
    for e in evals:
        pi = e["prompt_index"]
        alpha = e["alpha"]
        pct = e["score"]["score_pct"]
        passed = e["score"]["passed"]
        total = e["score"]["total_checks"]
        by_alpha[alpha].append((pi, pct, passed, total))
        print(f"  p{pi} a={alpha:.2f}: {pct:.1f}% ({passed}/{total})")

    print(f"\n  Per-alpha averages:")
    for a in sorted(by_alpha):
        vals = [x[1] for x in by_alpha[a]]
        print(f"    a={a:.2f}: {sum(vals)/len(vals):.1f}% (n={len(vals)})")

    all_scores = [e["score"]["score_pct"] for e in evals]
    print(f"  Overall avg: {sum(all_scores)/len(all_scores):.1f}%")
