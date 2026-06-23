"""Phase 1.2 analysis: physics-aware evaluation scores."""
import json, os, statistics

RESULTS = "results"

def load_eval(dirname):
    path = os.path.join(RESULTS, dirname, "evaluation_v2.json")
    with open(path) as f:
        return json.load(f)

def load_prompts():
    with open("prompts.jsonl") as f:
        return [json.loads(l) for l in f]

prompts = load_prompts()
n = len(prompts)

tiers = {}
for i, p in enumerate(prompts):
    tiers.setdefault(p["difficulty"], []).append(i)

tier_order = ["easy", "medium", "hard", "new", "extreme1", "extreme2",
              "extreme3", "extreme4", "extreme5", "extreme6", "extreme7"]

exps = {
    "zeroshot_baseline": load_eval("zeroshot_baseline"),
    "fewshot_baseline": load_eval("fewshot_baseline"),
    "zeroshot_pacd": load_eval("zeroshot_pacd"),
    "fewshot_pacd": load_eval("fewshot_pacd"),
    "fewshot_pacd_fine": load_eval("fewshot_pacd_fine"),
}

def build_tables(edata, score_key="physics_score"):
    """Returns {prompt_id: {alpha: score_pct}}"""
    t = {}
    for entry in edata:
        pid = f"p{entry['prompt_index']}"
        alpha = entry["alpha"]
        score = entry[score_key]["score_pct"]
        t.setdefault(pid, {})[alpha] = score
    return t

# Build tables for physics, structural, and combined
for score_type in ["physics_score", "structural_score", "combined_score"]:
    tables = {k: build_tables(v, score_type) for k, v in exps.items()}

    label = score_type.replace("_score", "").upper()
    print(f"\n{'='*80}")
    print(f"  {label} SCORES")
    print(f"{'='*80}")

    # Headlines
    for name, shortname in [("zeroshot_baseline", "ZS-Base"), ("fewshot_baseline", "FS-Base")]:
        t = tables[name]
        scores = [list(t[f"p{i}"].values())[0] for i in range(n) if f"p{i}" in t]
        print(f"  {shortname}: {statistics.mean(scores):.1f}% (n={len(scores)})")

    for name, shortname in [("zeroshot_pacd", "ZS-PACD"), ("fewshot_pacd", "FS-PACD"), ("fewshot_pacd_fine", "FS-Fine")]:
        t = tables[name]
        all_alphas = sorted(set(a for pid in t for a in t[pid]))
        print(f"\n  {shortname}:")
        best_avg = 0
        best_a = 0
        for a in all_alphas:
            scores = [t[f"p{i}"][a] for i in range(n) if f"p{i}" in t and a in t[f"p{i}"]]
            avg = statistics.mean(scores) if scores else 0
            if avg > best_avg:
                best_avg = avg
                best_a = a
            print(f"    a={a:.2f}: {avg:.1f}% (n={len(scores)})")
        print(f"    BEST: a={best_a:.2f} -> {best_avg:.1f}%")

# ─── Focus on PHYSICS scores with per-tier detail ───────────────────────────
print(f"\n{'='*80}")
print(f"  PHYSICS SCORE DETAIL")
print(f"{'='*80}")

ptables = {k: build_tables(v, "physics_score") for k, v in exps.items()}

fb = ptables["fewshot_baseline"]
fp = ptables["fewshot_pacd"]
ff = ptables["fewshot_pacd_fine"]

fp_alphas = sorted(set(a for pid in fp for a in fp[pid]))

print(f"\n--- Per-Tier FS-Base vs FS-PACD (PHYSICS) ---")
print(f"{'Tier':<12} {'n':>3} {'FS-Base':>8} ", end="")
for a in fp_alphas:
    print(f"{'a='+str(a):>8} ", end="")
print(f"{'Best D':>8}")

for tier in tier_order:
    if tier not in tiers:
        continue
    pids = tiers[tier]
    fb_scores = [list(fb[f"p{i}"].values())[0] for i in pids if f"p{i}" in fb]
    fb_avg = statistics.mean(fb_scores) if fb_scores else 0
    print(f"{tier:<12} {len(pids):>3} {fb_avg:>7.1f}%", end=" ")
    best_delta = -999
    for a in fp_alphas:
        scores = [fp[f"p{i}"][a] for i in pids if f"p{i}" in fp and a in fp[f"p{i}"]]
        if scores:
            avg = statistics.mean(scores)
            delta = avg - fb_avg
            if delta > best_delta:
                best_delta = delta
            print(f"{avg:>7.1f}%", end=" ")
        else:
            print(f"{'N/A':>8}", end=" ")
    print(f"{best_delta:>+7.1f}pp")

# FS-Fine per tier
ff_alphas = sorted(set(a for pid in ff for a in ff[pid]))
print(f"\n--- Per-Tier FS-Fine (PHYSICS) ---")
print(f"{'Tier':<12} {'n':>3} {'FS-Base':>8} ", end="")
for a in ff_alphas:
    print(f"{'a='+str(a):>8} ", end="")
print(f"{'Best D':>8}")

for tier in tier_order:
    if tier not in tiers:
        continue
    pids = tiers[tier]
    fb_scores = [list(fb[f"p{i}"].values())[0] for i in pids if f"p{i}" in fb]
    fb_avg = statistics.mean(fb_scores) if fb_scores else 0
    print(f"{tier:<12} {len(pids):>3} {fb_avg:>7.1f}%", end=" ")
    best_delta = -999
    for a in ff_alphas:
        scores = [ff[f"p{i}"][a] for i in pids if f"p{i}" in ff and a in ff[f"p{i}"]]
        if scores:
            avg = statistics.mean(scores)
            delta = avg - fb_avg
            if delta > best_delta:
                best_delta = delta
            print(f"{avg:>7.1f}%", end=" ")
        else:
            print(f"{'N/A':>8}", end=" ")
    print(f"{best_delta:>+7.1f}pp")

# Per-prompt physics detail
print(f"\n--- Per-Prompt PHYSICS (best alpha) ---")
print(f"{'ID':<5} {'Diff':<10} {'Solver':<30} {'FS-B':>6} {'FS-P':>12} {'FS-F':>12} {'D-P':>6} {'D-F':>6}")
for i in range(n):
    pid = f"p{i}"
    diff = prompts[i]["difficulty"]
    solver = prompts[i].get("expected_application", "?")
    fb_s = list(fb[pid].values())[0] if pid in fb else 0

    if pid in fp:
        best_fp = max(fp[pid].items(), key=lambda x: x[1])
        fp_str = f"{best_fp[1]:.1f}({best_fp[0]:.2f})"
        fp_delta = best_fp[1] - fb_s
    else:
        fp_str = "N/A"
        fp_delta = 0

    if pid in ff:
        best_ff = max(ff[pid].items(), key=lambda x: x[1])
        ff_str = f"{best_ff[1]:.1f}({best_ff[0]:.2f})"
        ff_delta = best_ff[1] - fb_s
    else:
        ff_str = "N/A"
        ff_delta = 0

    print(f"{pid:<5} {diff:<10} {solver:<30} {fb_s:>5.1f} {fp_str:>12} {ff_str:>12} {fp_delta:>+5.1f} {ff_delta:>+5.1f}")

# Win/Loss for physics
print(f"\n--- Win/Tie/Loss (PHYSICS) ---")
for name, label, alphas_to_check in [
    ("fewshot_pacd", "FS-PACD", fp_alphas),
    ("fewshot_pacd_fine", "FS-Fine", ff_alphas),
]:
    t = ptables[name]
    for a in alphas_to_check:
        wins = ties = losses = 0
        for i in range(n):
            pid = f"p{i}"
            base = list(fb[pid].values())[0] if pid in fb else 0
            if pid in t and a in t[pid]:
                pacd = t[pid][a]
                if pacd > base:
                    wins += 1
                elif pacd == base:
                    ties += 1
                else:
                    losses += 1
        print(f"  {label} a={a:.2f}: {wins}W / {ties}T / {losses}L")

# Most common physics failures in FS-Base
print(f"\n--- Most Common Physics Failures (FS Baseline) ---")
fail_counts = {}
for entry in exps["fewshot_baseline"]:
    for section, checks in entry.get("physics_checks", {}).items():
        for key, val in checks.items():
            if key.startswith("_"):
                continue
            if isinstance(val, bool) and not val:
                fk = f"{section}/{key}"
                fail_counts[fk] = fail_counts.get(fk, 0) + 1

for fk, count in sorted(fail_counts.items(), key=lambda x: -x[1])[:20]:
    print(f"  {fk}: {count}/{len(exps['fewshot_baseline'])} ({100*count/len(exps['fewshot_baseline']):.0f}%)")
