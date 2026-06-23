#!/usr/bin/env python3
"""Quick analysis of raw vs repair execution results."""
import json
from collections import defaultdict, Counter

def analyze(path, label):
    data = json.load(open(path))
    print(f"=== {label} (n={len(data)}) ===")
    mesh_ok = sum(1 for r in data if r.get("mesh_ok"))
    init_ok = sum(1 for r in data if r.get("init_ok"))
    steps_ok = sum(1 for r in data if r.get("steps_ok"))
    completed = sum(1 for r in data if r.get("convergence") == "completed")
    print(f"  Mesh OK: {mesh_ok}/{len(data)}")
    print(f"  Init OK: {init_ok}/{len(data)}")
    print(f"  Steps OK: {steps_ok}/{len(data)}")
    print(f"  Completed: {completed}/{len(data)}")

    # Per experiment
    exp = defaultdict(lambda: {"n": 0, "mesh": 0, "init": 0, "steps": 0, "completed": 0})
    for r in data:
        parts = r["case"].split("_", 1)
        e = parts[1]
        exp[e]["n"] += 1
        if r.get("mesh_ok"): exp[e]["mesh"] += 1
        if r.get("init_ok"): exp[e]["init"] += 1
        if r.get("steps_ok"): exp[e]["steps"] += 1
        if r.get("convergence") == "completed": exp[e]["completed"] += 1
    print("\n  Per experiment:")
    for e in sorted(exp):
        s = exp[e]
        print(f"    {e:12s}: n={s['n']:2d}  mesh={s['mesh']:2d}  init={s['init']:2d}  steps={s['steps']:2d}  completed={s['completed']:2d}")

    # Fatal messages
    fatals = Counter()
    for r in data:
        fm = r.get("fatal_msg", "")
        err = r.get("error", "")
        if r.get("convergence") == "completed":
            continue
        if "wallDist" in fm:
            fatals["wallDist undefined"] += 1
        elif "PIMPLE" in fm:
            fatals["PIMPLE undefined"] += 1
        elif "ill defined" in fm or "ill defined" in err:
            fatals["ill-defined entry"] += 1
        elif "invalid first" in fm:
            fatals["invalid first char"] += 1
        elif "Unknown" in fm:
            fatals["Unknown scheme"] += 1
        elif "wrong token" in fm:
            fatals["wrong token type"] += 1
        elif "blockMesh" in err.lower() or "no blockMeshDict" in err.lower():
            fatals["no blockMeshDict"] += 1
        elif "lookup" in err:
            fatals["mesh lookup/param error"] += 1
        elif fm:
            fatals["other fatal: " + fm[:60]] += 1
        elif err:
            fatals["other error: " + err[:60]] += 1
        elif r.get("stage") == "skip":
            fatals["SKIP (no controlDict/app)"] += 1
        else:
            fatals["unknown failure"] += 1
    print(f"\n  Failure taxonomy ({label}):")
    for msg, cnt in fatals.most_common():
        print(f"    {cnt:2d}x  {msg}")

    # Per-case detail for dual comparison
    case_status = {}
    for r in data:
        case_status[r["case"]] = r.get("convergence") == "completed"
    return case_status

print("=" * 70)
repair_status = analyze("foam_run_results.json", "REPAIR MODE")
print()
print("=" * 70)
raw_status = analyze("foam_run_results_raw.json", "RAW MODE")

# Dual comparison
print("\n" + "=" * 70)
print("=== DUAL PROTOCOL COMPARISON ===")
both_comp = 0
repair_only = 0
raw_only = 0
both_fail = 0
for case in sorted(set(repair_status) | set(raw_status)):
    rep = repair_status.get(case, False)
    raw = raw_status.get(case, False)
    if rep and raw: both_comp += 1
    elif rep and not raw: repair_only += 1
    elif not rep and raw: raw_only += 1
    else: both_fail += 1

print(f"  Both completed: {both_comp}")
print(f"  Repair-only:    {repair_only}")
print(f"  Raw-only:       {raw_only}")
print(f"  Both failed:    {both_fail}")
total = both_comp + repair_only + raw_only + both_fail
print(f"  Total cases:    {total}")

# McNemar
from math import comb
b, c = raw_only, repair_only
n = b + c
if n > 0:
    k = min(b, c)
    p = sum(comb(n, i) * 0.5**n for i in range(k + 1)) * 2
    p = min(p, 1.0)
    print(f"\n  McNemar: b={b} (raw-only), c={c} (repair-only)")
    print(f"  Exact two-sided p = {p:.6f}")

# Tier 1
print("\n" + "=" * 70)
print("=== TIER 1 (foamDictionary) ===")
t1 = json.load(open("foam_validate_results.json"))
t1_exp = defaultdict(lambda: {"n": 0, "ok": 0})
for r in t1:
    parts = r["case"].split("_", 1)
    e = parts[1]
    t1_exp[e]["n"] += 1
    if r.get("system_all_ok"):
        t1_exp[e]["ok"] += 1
total_ok = sum(s["ok"] for s in t1_exp.values())
total_n = sum(s["n"] for s in t1_exp.values())
print(f"  Overall: {total_ok}/{total_n}")
for e in sorted(t1_exp):
    s = t1_exp[e]
    pct = 100 * s["ok"] / s["n"] if s["n"] else 0
    print(f"    {e:12s}: {s['ok']:2d}/{s['n']:2d} ({pct:.0f}%)")
