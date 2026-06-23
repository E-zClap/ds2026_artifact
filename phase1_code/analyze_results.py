"""One-shot analysis of 46-prompt benchmark results."""
import json, os, statistics

RESULTS = "results"

def load_eval(dirname):
    path = os.path.join(RESULTS, dirname, "evaluation.json")
    with open(path) as f:
        return json.load(f)

def load_prompts():
    with open("prompts.jsonl") as f:
        return [json.loads(l) for l in f]

prompts = load_prompts()
n = len(prompts)

# Difficulty tiers
tiers = {}
for i, p in enumerate(prompts):
    d = p["difficulty"]
    tiers.setdefault(d, []).append(i)

tier_order = ["easy", "medium", "hard", "new", "extreme1", "extreme2",
              "extreme3", "extreme4", "extreme5", "extreme6", "extreme7"]

# Load all evaluations
exps = {
    "zeroshot_baseline": load_eval("zeroshot_baseline"),
    "fewshot_baseline": load_eval("fewshot_baseline"),
    "zeroshot_pacd": load_eval("zeroshot_pacd"),
    "fewshot_pacd": load_eval("fewshot_pacd"),
    "fewshot_pacd_fine": load_eval("fewshot_pacd_fine"),
}

def build_score_table(edata):
    """Returns {prompt_id: {alpha: score_pct}}"""
    table = {}
    for entry in edata:
        pid = f"p{entry['prompt_index']}"
        alpha = entry["alpha"]
        score = entry["score"]["score_pct"]
        table.setdefault(pid, {})[alpha] = score
    return table

tables = {k: build_score_table(v) for k, v in exps.items()}

# --- HEADLINE AVERAGES ---
print("=" * 80)
print("HEADLINE AVERAGES")
print("=" * 80)

# Baselines
for name, label in [("zeroshot_baseline", "ZS-Base"), ("fewshot_baseline", "FS-Base")]:
    scores = [list(tables[name][f"p{i}"].values())[0] for i in range(n) if f"p{i}" in tables[name]]
    print(f"{label}: {statistics.mean(scores):.1f}% (n={len(scores)})")

# PACD per-alpha
for name, label in [("zeroshot_pacd", "ZS-PACD"), ("fewshot_pacd", "FS-PACD"), ("fewshot_pacd_fine", "FS-Fine")]:
    t = tables[name]
    all_alphas = sorted(set(a for pid in t for a in t[pid]))
    print(f"\n{label}:")
    alpha_avgs = {}
    for a in all_alphas:
        scores = [t[f"p{i}"][a] for i in range(n) if f"p{i}" in t and a in t[f"p{i}"]]
        avg = statistics.mean(scores) if scores else 0
        alpha_avgs[a] = (avg, len(scores))
        print(f"  a={a:.2f}: {avg:.1f}% (n={len(scores)})")
    
    best_a = max(alpha_avgs, key=lambda x: alpha_avgs[x][0])
    print(f"  BEST: a={best_a:.2f} → {alpha_avgs[best_a][0]:.1f}%")

# --- PER-TIER ANALYSIS ---
print("\n" + "=" * 80)
print("PER-TIER ANALYSIS")
print("=" * 80)

# ZS-Base per tier
zb = tables["zeroshot_baseline"]
fb = tables["fewshot_baseline"]
zp = tables["zeroshot_pacd"]
fp = tables["fewshot_pacd"]
ff = tables["fewshot_pacd_fine"]

# Find best complete alpha for ZS-PACD (one with all 46 prompts, or most)
zp_alphas = sorted(set(a for pid in zp for a in zp[pid]))
print(f"\nZS-PACD available alphas and coverage:")
for a in zp_alphas:
    count = sum(1 for i in range(n) if f"p{i}" in zp and a in zp[f"p{i}"])
    print(f"  a={a:.2f}: {count}/{n} prompts")

print("\n--- Per-Tier ZS-Base vs ZS-PACD ---")
print(f"{'Tier':<12} {'n':>3} {'ZS-Base':>8} ", end="")
for a in zp_alphas:
    print(f"{'a='+str(a):>8} ", end="")
print(f"{'Best Δ':>8}")

for tier in tier_order:
    if tier not in tiers:
        continue
    pids = tiers[tier]
    # ZS base
    zb_scores = [list(zb[f"p{i}"].values())[0] for i in pids if f"p{i}" in zb]
    zb_avg = statistics.mean(zb_scores) if zb_scores else 0
    print(f"{tier:<12} {len(pids):>3} {zb_avg:>7.1f}%", end=" ")
    
    best_delta = -999
    for a in zp_alphas:
        scores = [zp[f"p{i}"][a] for i in pids if f"p{i}" in zp and a in zp[f"p{i}"]]
        if scores:
            avg = statistics.mean(scores)
            delta = avg - zb_avg
            if delta > best_delta:
                best_delta = delta
            print(f"{avg:>7.1f}%", end=" ")
        else:
            print(f"{'N/A':>8}", end=" ")
    print(f"{best_delta:>+7.1f}pp")

print("\n--- Per-Tier FS-Base vs FS-PACD ---")
fp_alphas = sorted(set(a for pid in fp for a in fp[pid]))
print(f"{'Tier':<12} {'n':>3} {'FS-Base':>8} ", end="")
for a in fp_alphas:
    print(f"{'a='+str(a):>8} ", end="")
print(f"{'Best Δ':>8}")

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

print("\n--- Per-Tier FS-Fine ---")
ff_alphas = sorted(set(a for pid in ff for a in ff[pid]))
print(f"{'Tier':<12} {'n':>3} {'FS-Base':>8} ", end="")
for a in ff_alphas:
    print(f"{'a='+str(a):>8} ", end="")
print(f"{'Best Δ':>8}")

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

# --- PER-PROMPT TABLE ---
print("\n" + "=" * 80)
print("PER-PROMPT TABLE (Best alpha per experiment)")
print("=" * 80)
print(f"{'ID':<5} {'Diff':<10} {'Solver':<30} {'ZS-B':>6} {'FS-B':>6} {'ZS-P best':>10} {'FS-P best':>10} {'FS-F best':>10}")
for i in range(n):
    pid = f"p{i}"
    diff = prompts[i]["difficulty"]
    solver = prompts[i].get("expected_application", "?")
    
    zb_s = list(zb[pid].values())[0] if pid in zb else 0
    fb_s = list(fb[pid].values())[0] if pid in fb else 0
    
    # Best ZS-PACD
    if pid in zp:
        best_zp = max(zp[pid].items(), key=lambda x: x[1])
        zp_str = f"{best_zp[1]:.1f}({best_zp[0]:.2f})"
    else:
        zp_str = "N/A"
    
    # Best FS-PACD
    if pid in fp:
        best_fp = max(fp[pid].items(), key=lambda x: x[1])
        fp_str = f"{best_fp[1]:.1f}({best_fp[0]:.2f})"
    else:
        fp_str = "N/A"
    
    # Best FS-Fine
    if pid in ff:
        best_ff = max(ff[pid].items(), key=lambda x: x[1])
        ff_str = f"{best_ff[1]:.1f}({best_ff[0]:.2f})"
    else:
        ff_str = "N/A"
    
    print(f"{pid:<5} {diff:<10} {solver:<30} {zb_s:>5.1f} {fb_s:>5.1f} {zp_str:>10} {fp_str:>10} {ff_str:>10}")

# --- SOLVER-LEVEL ANALYSIS ---
print("\n" + "=" * 80) 
print("PER-SOLVER ANALYSIS (ZS-PACD a=0.70 which has full coverage)")
print("=" * 80)
solvers = {}
for i in range(n):
    s = prompts[i].get("expected_application", "?")
    solvers.setdefault(s, []).append(i)

print(f"{'Solver':<35} {'n':>3} {'ZS-Base':>8} {'ZS-PACD':>8} {'Delta':>8} {'FS-Base':>8} {'FS-PACD':>8} {'Delta':>8}")
for s in sorted(solvers.keys()):
    pids = solvers[s]
    zb_scores = [list(zb[f"p{i}"].values())[0] for i in pids if f"p{i}" in zb]
    zp_scores = [zp[f"p{i}"][0.70] for i in pids if f"p{i}" in zp and 0.70 in zp[f"p{i}"]]
    fb_scores = [list(fb[f"p{i}"].values())[0] for i in pids if f"p{i}" in fb]
    fp_scores = [fp[f"p{i}"][0.10] for i in pids if f"p{i}" in fp and 0.10 in fp[f"p{i}"]]
    
    zb_avg = statistics.mean(zb_scores) if zb_scores else 0
    zp_avg = statistics.mean(zp_scores) if zp_scores else 0
    fb_avg = statistics.mean(fb_scores) if fb_scores else 0
    fp_avg = statistics.mean(fp_scores) if fp_scores else 0
    
    print(f"{s:<35} {len(pids):>3} {zb_avg:>7.1f}% {zp_avg:>7.1f}% {zp_avg-zb_avg:>+7.1f}pp {fb_avg:>7.1f}% {fp_avg:>7.1f}% {fp_avg-fb_avg:>+7.1f}pp")

# --- MISSING DATA ---
print("\n" + "=" * 80)
print("MISSING ZS-PACD DATA")
print("=" * 80)
for a in zp_alphas:
    missing = [i for i in range(n) if f"p{i}" not in zp or a not in zp[f"p{i}"]]
    if missing:
        print(f"a={a:.2f}: missing {len(missing)} prompts: {missing}")

# --- SUMMARY STATS ---
print("\n" + "=" * 80)
print("SUMMARY STATISTICS")
print("=" * 80)

# Overall ZS-PACD improvement using a=0.70 (complete coverage)
zb_all = [list(zb[f"p{i}"].values())[0] for i in range(n)]
zp_070 = [zp[f"p{i}"][0.70] for i in range(n) if f"p{i}" in zp and 0.70 in zp[f"p{i}"]]
fb_all = [list(fb[f"p{i}"].values())[0] for i in range(n)]
fp_010 = [fp[f"p{i}"][0.10] for i in range(n)]
ff_008 = [ff[f"p{i}"][0.08] for i in range(n)]

print(f"ZS-Base mean: {statistics.mean(zb_all):.1f}%, stdev: {statistics.stdev(zb_all):.1f}%")
print(f"ZS-PACD a=0.70 mean: {statistics.mean(zp_070):.1f}%, stdev: {statistics.stdev(zp_070):.1f}% (n={len(zp_070)})")
print(f"  Delta: {statistics.mean(zp_070)-statistics.mean(zb_all):+.1f}pp")
print(f"FS-Base mean: {statistics.mean(fb_all):.1f}%, stdev: {statistics.stdev(fb_all):.1f}%")
print(f"FS-PACD a=0.10 mean: {statistics.mean(fp_010):.1f}%, stdev: {statistics.stdev(fp_010):.1f}%")
print(f"  Delta: {statistics.mean(fp_010)-statistics.mean(fb_all):+.1f}pp")
print(f"FS-Fine a=0.08 mean: {statistics.mean(ff_008):.1f}%, stdev: {statistics.stdev(ff_008):.1f}%")
print(f"  Delta: {statistics.mean(ff_008)-statistics.mean(fb_all):+.1f}pp")

# win/loss counts
zp_wins = sum(1 for i in range(n) if f"p{i}" in zp and 0.70 in zp[f"p{i}"] and zp[f"p{i}"][0.70] > list(zb[f"p{i}"].values())[0])
zp_ties = sum(1 for i in range(n) if f"p{i}" in zp and 0.70 in zp[f"p{i}"] and zp[f"p{i}"][0.70] == list(zb[f"p{i}"].values())[0])
zp_loss = sum(1 for i in range(n) if f"p{i}" in zp and 0.70 in zp[f"p{i}"] and zp[f"p{i}"][0.70] < list(zb[f"p{i}"].values())[0])
print(f"\nZS-PACD a=0.70 vs ZS-Base: {zp_wins}W / {zp_ties}T / {zp_loss}L")

fp_wins = sum(1 for i in range(n) if fp[f"p{i}"][0.10] > list(fb[f"p{i}"].values())[0])
fp_ties = sum(1 for i in range(n) if fp[f"p{i}"][0.10] == list(fb[f"p{i}"].values())[0])
fp_loss = sum(1 for i in range(n) if fp[f"p{i}"][0.10] < list(fb[f"p{i}"].values())[0])
print(f"FS-PACD a=0.10 vs FS-Base: {fp_wins}W / {fp_ties}T / {fp_loss}L")

# Prompt-level best-alpha ZS-PACD (use any alpha, pick best per prompt)
zp_best_per_prompt = []
for i in range(n):
    pid = f"p{i}"
    if pid in zp and zp[pid]:
        best = max(zp[pid].values())
        zp_best_per_prompt.append(best)
print(f"\nZS-PACD oracle (best-alpha per prompt): {statistics.mean(zp_best_per_prompt):.1f}% (n={len(zp_best_per_prompt)})")
print(f"  Oracle delta vs ZS-Base: {statistics.mean(zp_best_per_prompt)-statistics.mean(zb_all):+.1f}pp")
