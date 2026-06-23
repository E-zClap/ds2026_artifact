"""Compare physics check failures: FS-Base vs FS-PACD(a=0.10) vs FS-Fine(a=0.08)."""
import json, os

RESULTS = "results"

def load_eval(dirname):
    path = os.path.join(RESULTS, dirname, "evaluation_v2.json")
    with open(path) as f:
        return json.load(f)

fb = load_eval("fewshot_baseline")
fp = load_eval("fewshot_pacd")
ff = load_eval("fewshot_pacd_fine")

# Filter PACD to alpha=0.10, Fine to alpha=0.08
fp10 = [e for e in fp if abs(e["alpha"] - 0.10) < 0.001]
ff08 = [e for e in ff if abs(e["alpha"] - 0.08) < 0.001]

def count_failures(entries):
    fails = {}
    total = len(entries)
    for entry in entries:
        for section, checks in entry.get("physics_checks", {}).items():
            for key, val in checks.items():
                if key.startswith("_"):
                    continue
                fk = f"{section}/{key}"
                if isinstance(val, bool) and not val:
                    fails[fk] = fails.get(fk, 0) + 1
    return fails, total

fb_fails, fb_n = count_failures(fb)
fp_fails, fp_n = count_failures(fp10)
ff_fails, ff_n = count_failures(ff08)

all_keys = sorted(set(list(fb_fails.keys()) + list(fp_fails.keys()) + list(ff_fails.keys())))

print(f"{'Check':<45} {'Base':>6} {'PACD':>6} {'Fine':>6} {'D-P':>6} {'D-F':>6}")
print("-" * 80)
for k in all_keys:
    fb_c = fb_fails.get(k, 0)
    fp_c = fp_fails.get(k, 0)
    ff_c = ff_fails.get(k, 0)
    dp = fp_c - fb_c
    df = ff_c - fb_c
    print(f"{k:<45} {fb_c:>5}  {fp_c:>5}  {ff_c:>5}  {dp:>+5}  {df:>+5}")

print(f"\n{'TOTAL FAILURES':<45} {sum(fb_fails.values()):>5}  {sum(fp_fails.values()):>5}  {sum(ff_fails.values()):>5}")

# Per-solver summary
print(f"\n\n--- Physics Score by Solver Family ---")
prompts = []
with open("prompts.jsonl") as f:
    for line in f:
        prompts.append(json.loads(line))

solver_scores = {}
for name, entries, label in [(None, fb, "FS-Base"), (None, fp10, "FS-PACD(0.10)"), (None, ff08, "FS-Fine(0.08)")]:
    for entry in entries:
        pid = entry["prompt_index"]
        solver = prompts[pid]["expected_application"]
        score = entry["physics_score"]["score_pct"]
        solver_scores.setdefault(solver, {}).setdefault(label if label else name, []).append(score)

# Use proper labels
for name, entries, label in [("FS-Base", fb, "FS-Base"), ("FS-PACD(0.10)", fp10, "FS-PACD(0.10)"), ("FS-Fine(0.08)", ff08, "FS-Fine(0.08)")]:
    for entry in entries:
        pid = entry["prompt_index"]
        solver = prompts[pid]["expected_application"]
        score = entry["physics_score"]["score_pct"]
        solver_scores.setdefault(solver, {}).setdefault(label, []).append(score)

# Recompute cleanly
solver_scores = {}
for label, entries in [("Base", fb), ("PACD", fp10), ("Fine", ff08)]:
    for entry in entries:
        pid = entry["prompt_index"]
        solver = prompts[pid]["expected_application"]
        score = entry["physics_score"]["score_pct"]
        solver_scores.setdefault(solver, {}).setdefault(label, []).append(score)

import statistics
print(f"{'Solver':<35} {'n':>3} {'Base':>7} {'PACD':>7} {'Fine':>7} {'D-P':>7} {'D-F':>7}")
for solver in sorted(solver_scores.keys()):
    d = solver_scores[solver]
    base = statistics.mean(d.get("Base", [0]))
    pacd = statistics.mean(d.get("PACD", [0]))
    fine = statistics.mean(d.get("Fine", [0]))
    n = len(d.get("Base", []))
    print(f"{solver:<35} {n:>3} {base:>6.1f}% {pacd:>6.1f}% {fine:>6.1f}% {pacd-base:>+6.1f} {fine-base:>+6.1f}")
