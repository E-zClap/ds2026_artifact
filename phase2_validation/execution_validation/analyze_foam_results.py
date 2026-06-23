#!/usr/bin/env python3
"""
Analyze results from foam_validate.sh (Tier 1) and foam_run.sh (Tier 2).

Produces summary tables for the paper, computes paired comparisons,
and correlates with static evaluator scores.

Usage:
    # After Tier 1 only:
    python analyze_foam_results.py --tier1 foam_validate_results.json

    # After Tier 2:
    python analyze_foam_results.py --tier2 foam_run_results.json

    # Both:
    python analyze_foam_results.py --tier1 foam_validate_results.json --tier2 foam_run_results.json
"""

import argparse
import json
import re
import sys
from math import comb
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def load_json_safe(filepath):
    """Load JSON with fallback repair for malformed files."""
    text = Path(filepath).read_text(encoding="utf-8", errors="replace")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        print(f"  [WARN] {filepath} has malformed JSON — attempting repair...")
        # Try to extract individual {...} records
        records = []
        for m in re.finditer(r'\{[^{}]*\}', text):
            try:
                records.append(json.loads(m.group()))
            except json.JSONDecodeError:
                # Strip the problematic log_tail / error fields and retry
                cleaned = re.sub(r'"(?:log_tail|error)"\s*:\s*"[^"]*"',
                                 '"log_tail": ""', m.group())
                try:
                    records.append(json.loads(cleaned))
                except json.JSONDecodeError:
                    continue
        if records:
            print(f"  [WARN] Recovered {len(records)} records from malformed JSON")
        else:
            print(f"  [ERROR] Could not recover any records from {filepath}")
        return records
from config import EXPERIMENTS, FROZEN_ALPHA, SOLVER_TO_FAMILY
from bootstrap_significance import load_eval, build_score_map


def _load_pids():
    """Load prompt IDs from execution_subset.jsonl (written by extract_cases.py)."""
    subset_file = Path(__file__).resolve().parent / "execution_subset.jsonl"
    pids = []
    with open(subset_file, encoding="utf-8") as f:
        for line in f:
            pids.append(json.loads(line)["id"])
    return pids


PIDS = _load_pids()


def parse_case_name(case_name):
    """Parse 'p2_zs_pacd' into (pid, experiment)."""
    parts = case_name.split("_", 1)
    return parts[0], parts[1]


def mcnemar_exact(b, c):
    """Two-sided exact McNemar test on discordant pairs."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = sum(comb(n, i) * 0.5**n for i in range(k + 1)) * 2
    return min(p, 1.0)


def load_score_maps():
    """Load all static score maps."""
    maps = {}
    maps["zs_base_v1"] = build_score_map(
        load_eval(EXPERIMENTS["zs_base"], "v1"), "v1")
    maps["zs_pacd_v1"] = build_score_map(
        load_eval(EXPERIMENTS["zs_pacd"], "v1"), "v1",
        alpha=FROZEN_ALPHA["zs_pacd_structural"])
    maps["fs_base_v2"] = build_score_map(
        load_eval(EXPERIMENTS["fs_base"], "v2"), "v2", "physics")
    maps["fs_fine_v2"] = build_score_map(
        load_eval(EXPERIMENTS["fs_fine"], "v2"), "v2", "physics",
        alpha=FROZEN_ALPHA["fs_pacd"])
    return maps


def analyze_tier1(results_file):
    """Analyze foamDictionary validation results."""
    results = load_json_safe(results_file)

    # Build lookup: case_name -> system_all_ok
    status = {}
    file_details = {}
    for r in results:
        status[r["case"]] = r["system_all_ok"]
        file_details[r["case"]] = r["files"]

    print("=" * 80)
    print("TIER 1: OpenFOAM foamDictionary Validation")
    print("=" * 80)

    # Per-experiment summary
    print("\n--- Experiment-level summary ---")
    print(f"  {'Experiment':<14s} {'foam_OK':>8s} {'foam_FAIL':>10s} {'N/A':>6s} {'Rate':>8s}")
    for exp in ["zs_base", "zs_pacd", "fs_base", "fs_fine"]:
        ok = fail = na = 0
        for pid in PIDS:
            case = f"{pid}_{exp}"
            if case in status:
                if status[case]:
                    ok += 1
                else:
                    fail += 1
            else:
                na += 1
        total = ok + fail
        rate = f"{ok/total*100:.0f}%" if total > 0 else "-"
        print(f"  {exp:<14s} {ok:>8d} {fail:>10d} {na:>6d} {rate:>8s}")

    # Per-prompt table
    print(f"\n--- Per-prompt comparison ---")
    print(f"  {'PID':<6s} {'ZS-Base':>8s} {'ZS-PACD':>8s} {'FS-Base':>8s} {'FS-Fine':>8s}")
    for pid in PIDS:
        row = f"  {pid:<6s}"
        for exp in ["zs_base", "zs_pacd", "fs_base", "fs_fine"]:
            case = f"{pid}_{exp}"
            if case in status:
                row += f" {'OK':>8s}" if status[case] else f" {'FAIL':>8s}"
            else:
                row += f" {'N/E':>8s}"
        print(row)

    # Per-file failure details
    print(f"\n--- File-level failure details ---")
    for case_name, files in sorted(file_details.items()):
        failures = [f for f in files if not f.get("foam_parse", False)]
        if failures:
            for f in failures:
                print(f"  {case_name}: {f['file']} -> {f.get('error','?')[:100]}")

    # McNemar: ZS-Base vs ZS-PACD
    print(f"\n--- McNemar test: ZS-Base vs ZS-PACD ---")
    a = b = c = d = 0
    for pid in PIDS:
        base_case = f"{pid}_zs_base"
        pacd_case = f"{pid}_zs_pacd"
        base_ok = status.get(base_case, None)
        pacd_ok = status.get(pacd_case, None)
        # Only count if both cases exist
        if base_ok is not None and pacd_ok is not None:
            if base_ok and pacd_ok: a += 1
            elif base_ok and not pacd_ok: b += 1
            elif not base_ok and pacd_ok: c += 1
            else: d += 1
        elif base_ok is None and pacd_ok is not None:
            # base not extractable, treat as fail
            if pacd_ok: c += 1
            else: d += 1
        elif pacd_ok is None and base_ok is not None:
            if base_ok: b += 1
            else: d += 1
        else:
            d += 1  # both not extractable

    print(f"  Both OK: {a}, Base-only OK: {b}, PACD-only OK: {c}, Both FAIL/NE: {d}")
    p_val = mcnemar_exact(b, c)
    print(f"  Exact binomial p = {p_val:.4f}")

    # Correlation with static scores
    print(f"\n--- Score correlation (ZS-PACD, V1 structural) ---")
    score_maps = load_score_maps()
    ok_scores = []
    fail_scores = []
    for pid in PIDS:
        case = f"{pid}_zs_pacd"
        score = score_maps["zs_pacd_v1"].get(pid)
        if score is None:
            continue
        if case in status and status[case]:
            ok_scores.append(score)
        else:
            fail_scores.append(score)

    if ok_scores and fail_scores:
        avg_ok = sum(ok_scores) / len(ok_scores)
        avg_fail = sum(fail_scores) / len(fail_scores)
        print(f"  foam-OK mean score:   {avg_ok:.1f}% (n={len(ok_scores)})")
        print(f"  foam-FAIL mean score: {avg_fail:.1f}% (n={len(fail_scores)})")
        print(f"  Difference: {avg_ok - avg_fail:+.1f}pp")

    return status


def analyze_tier2(results_file):
    """Analyze real solver execution results."""
    results = load_json_safe(results_file)

    print("\n" + "=" * 80)
    print("TIER 2: Real OpenFOAM Solver Execution")
    print("=" * 80)

    # Build lookup
    run_status = {}
    for r in results:
        run_status[r["case"]] = r

    # Per-experiment summary
    print("\n--- Experiment-level summary ---")
    header = f"  {'Experiment':<14s} {'mesh_OK':>8s} {'init_OK':>8s} {'steps_OK':>9s} {'completed':>10s} {'fatal':>7s} {'skip/NE':>8s}"
    print(header)
    for exp in ["zs_base", "zs_pacd", "fs_base", "fs_fine"]:
        mesh = init = steps = completed = fatal = skip = 0
        for pid in PIDS:
            case = f"{pid}_{exp}"
            if case not in run_status:
                skip += 1
                continue
            r = run_status[case]
            if r.get("stage") == "skip":
                skip += 1
                continue
            if r.get("mesh_ok"): mesh += 1
            if r.get("init_ok"): init += 1
            if r.get("steps_ok"): steps += 1
            if r.get("convergence") == "completed": completed += 1
            if r.get("convergence") == "fatal_error": fatal += 1
        print(f"  {exp:<14s} {mesh:>8d} {init:>8d} {steps:>9d} {completed:>10d} {fatal:>7d} {skip:>8d}")

    # Per-prompt table
    print(f"\n--- Per-prompt comparison (steps_ok) ---")
    print(f"  {'PID':<6s} {'Solver':<22s} {'ZS-Base':>8s} {'ZS-PACD':>8s} {'FS-Base':>8s} {'FS-Fine':>8s}")
    for pid in PIDS:
        # Get solver from any available result
        solver = "?"
        for exp in ["zs_pacd", "fs_fine", "fs_base", "zs_base"]:
            case = f"{pid}_{exp}"
            if case in run_status and run_status[case].get("application"):
                solver = run_status[case]["application"]
                break

        row = f"  {pid:<6s} {solver:<22s}"
        for exp in ["zs_base", "zs_pacd", "fs_base", "fs_fine"]:
            case = f"{pid}_{exp}"
            if case not in run_status:
                row += f" {'N/E':>8s}"
            elif run_status[case].get("stage") == "skip":
                row += f" {'SKIP':>8s}"
            elif run_status[case].get("steps_ok"):
                n = run_status[case].get("steps_completed", 0)
                row += f" {'OK':>5s}({n:>1})"
            elif run_status[case].get("init_ok"):
                row += f" {'INIT':>8s}"
            elif run_status[case].get("mesh_ok"):
                row += f" {'MESH':>8s}"
            else:
                row += f" {'FAIL':>8s}"
        print(row)

    # Fatal error details — INIT_FAIL cases
    print(f"\n--- Fatal errors (INIT_FAIL) ---")
    for case_name, r in sorted(run_status.items()):
        if r.get("convergence") in ("fatal_error", "unknown") and r.get("stage") == "run" and not r.get("steps_ok"):
            # Prefer extracted fatal_msg; fall back to log_tail
            msg = r.get("fatal_msg", "") or r.get("log_tail", "")
            # Show just the FOAM FATAL line (not full banner)
            if "--> FOAM FATAL" in msg:
                msg = msg[msg.index("--> FOAM FATAL"):]
            msg = msg[:300].replace("|", "\n    ")
            print(f"  {case_name}: {msg}")

    # Runtime fatal errors — RUN_OK cases that crashed after some steps
    print(f"\n--- Runtime errors (RUN_OK cases with fatal_error) ---")
    for case_name, r in sorted(run_status.items()):
        if r.get("convergence") == "fatal_error" and r.get("steps_ok"):
            msg = r.get("fatal_msg", "") or r.get("log_tail", "")
            if "--> FOAM FATAL" in msg:
                msg = msg[msg.index("--> FOAM FATAL"):]
            msg = msg[:300].replace("|", "\n    ")
            steps = r.get("steps_completed", "?")
            print(f"  {case_name} ({steps} steps): {msg}")

    # McNemar: steps_ok
    print(f"\n--- McNemar test: ZS-Base vs ZS-PACD (steps_ok) ---")
    a = b = c = d = 0
    for pid in PIDS:
        base_ok = run_status.get(f"{pid}_zs_base", {}).get("steps_ok", False)
        pacd_ok = run_status.get(f"{pid}_zs_pacd", {}).get("steps_ok", False)
        if base_ok and pacd_ok: a += 1
        elif base_ok and not pacd_ok: b += 1
        elif not base_ok and pacd_ok: c += 1
        else: d += 1
    print(f"  Both OK: {a}, Base-only: {b}, PACD-only: {c}, Both FAIL: {d}")
    p_val = mcnemar_exact(b, c)
    print(f"  Exact binomial p = {p_val:.4f}")

    # Family-level breakdown (steps_ok)
    print(f"\n--- Solver family breakdown (steps_ok) ---")
    families = {}
    subset = [json.loads(l) for l in open(Path(__file__).resolve().parent / "execution_subset.jsonl")]
    for s in subset:
        fam = SOLVER_TO_FAMILY.get(s["solver"], "unknown")
        families.setdefault(fam, []).append(s["id"])

    for fam in sorted(families):
        fpids = families[fam]
        print(f"  {fam} (n={len(fpids)}):")
        for exp in ["zs_base", "zs_pacd", "fs_base", "fs_fine"]:
            ok = sum(1 for p in fpids
                     if run_status.get(f"{p}_{exp}", {}).get("steps_ok", False))
            print(f"    {exp:<14s}: {ok}/{len(fpids)}")

    return run_status


def analyze_dual_protocol(raw_file, repair_file, compat_file=None):
    """Compare raw vs compat vs repair-harness execution results side by side."""
    raw_results = {r["case"]: r for r in load_json_safe(raw_file)}
    repair_results = {r["case"]: r for r in load_json_safe(repair_file)}
    compat_results = {r["case"]: r for r in load_json_safe(compat_file)} if compat_file else {}

    protocols = [("raw", raw_results)]
    if compat_results:
        protocols.append(("compat", compat_results))
    protocols.append(("repair", repair_results))

    print("\n" + "=" * 80)
    if compat_results:
        print("TIER 2: Three-Protocol Comparison (Raw → Compat → Repair)")
    else:
        print("TIER 2: Raw vs Repair-Harness Comparison")
    print("=" * 80)

    # Per-experiment summary for all protocols
    print(f"\n--- Experiment-level summary ---")
    proto_names = [p[0] for p in protocols]
    header_parts = [f"{'Experiment':<14s}"]
    sub_parts = [f"{'':14s}"]
    for pname in proto_names:
        header_parts.append(f"{'─ ' + pname + ' ─':^26s}")
        sub_parts.append(f"{'mesh':>6s} {'init':>6s} {'step':>6s} {'comp':>6s}")
    print("  " + " │ ".join(header_parts))
    print("  " + " │ ".join(sub_parts))
    print("  " + "─" * (18 + 29 * len(protocols)))
    for exp in ["zs_base", "zs_pacd", "fs_base", "fs_fine"]:
        row_parts = [f"{exp:<14s}"]
        for pname, status in protocols:
            m = i = s = c = 0
            for pid in PIDS:
                case = f"{pid}_{exp}"
                r = status.get(case, {})
                if r.get("mesh_ok"): m += 1
                if r.get("init_ok"): i += 1
                if r.get("steps_ok"): s += 1
                if r.get("convergence") == "completed": c += 1
            row_parts.append(f"{m:>6d} {i:>6d} {s:>6d} {c:>6d}")
        print("  " + " │ ".join(row_parts))

    # Per-prompt comparison (completed)
    proto_labels = " → ".join(p[0].capitalize() for p in protocols)
    print(f"\n--- Per-prompt: completed ({proto_labels}) ---")
    header = f"  {'PID':<6s}"
    for exp in ["zs_base", "zs_pacd", "fs_base", "fs_fine"]:
        header += f" {exp:>{6 + 2*len(protocols)}s}"
    print(header)
    for pid in PIDS:
        row = f"  {pid:<6s}"
        for exp in ["zs_base", "zs_pacd", "fs_base", "fs_fine"]:
            case = f"{pid}_{exp}"
            marks = []
            for _, status in protocols:
                c = status.get(case, {}).get("convergence", "")
                marks.append("✓" if c == "completed" else "✗")
            row += f"  {'→'.join(marks):>{4 + 2*len(protocols)}s}"
        print(row)

    # Attribution: count rescue patterns across protocols
    all_cases = set()
    for _, status in protocols:
        all_cases.update(status.keys())

    print(f"\n--- Protocol attribution (completed) ---")
    # For each pair of adjacent protocols
    for i in range(len(protocols) - 1):
        name_a, status_a = protocols[i]
        name_b, status_b = protocols[i + 1]
        a_only = b_only = both_ok = both_fail = 0
        for case in all_cases:
            a_comp = status_a.get(case, {}).get("convergence") == "completed"
            b_comp = status_b.get(case, {}).get("convergence") == "completed"
            if a_comp and b_comp: both_ok += 1
            elif a_comp and not b_comp: a_only += 1
            elif not a_comp and b_comp: b_only += 1
            else: both_fail += 1
        total = both_ok + a_only + b_only + both_fail
        print(f"\n  {name_a.capitalize()} → {name_b.capitalize()}:")
        print(f"    Both completed:           {both_ok:>3d} / {total}")
        print(f"    {name_a.capitalize()}-only completed:      {a_only:>3d} / {total}")
        print(f"    {name_b.capitalize()}-only completed:    {b_only:>3d} / {total}  (rescued by {name_b})")
        print(f"    Both failed:              {both_fail:>3d} / {total}")
        p_val = mcnemar_exact(a_only, b_only)
        print(f"    McNemar p = {p_val:.4f}")

    # Repair-burden analysis (from repair results)
    has_burden = any(r.get("repair_burden") for r in repair_results.values())
    if has_burden:
        print(f"\n--- Repair burden analysis ---")
        print(f"  {'Experiment':<14s} {'brace':>7s} {'compat_fvs':>11s} {'compat_sol':>11s} {'cont_fvs':>9s} {'cont_sol':>9s} {'repl_fvs':>9s} {'repl_sol':>9s}")
        for exp in ["zs_base", "zs_pacd", "fs_base", "fs_fine"]:
            counts = {k: 0 for k in ["brace_repair", "compat_fvschemes", "compat_fvsolution",
                                       "content_fvschemes", "content_fvsolution",
                                       "replaced_fvschemes", "replaced_fvsolution"]}
            n = 0
            for pid in PIDS:
                case = f"{pid}_{exp}"
                r = repair_results.get(case, {})
                rb = r.get("repair_burden")
                if rb:
                    n += 1
                    for k in counts:
                        if rb.get(k):
                            counts[k] += 1
            if n > 0:
                print(f"  {exp:<14s} {counts['brace_repair']:>5d}/{n:<1d} {counts['compat_fvschemes']:>9d}/{n:<1d} "
                      f"{counts['compat_fvsolution']:>9d}/{n:<1d} {counts['content_fvschemes']:>7d}/{n:<1d} "
                      f"{counts['content_fvsolution']:>7d}/{n:<1d} {counts['replaced_fvschemes']:>7d}/{n:<1d} "
                      f"{counts['replaced_fvsolution']:>7d}/{n:<1d}")

        # Per-case detail for completed cases
        print(f"\n--- Repair burden per completed case ---")
        for case, r in sorted(repair_results.items()):
            if r.get("convergence") == "completed" and r.get("repair_burden"):
                rb = r["repair_burden"]
                active = [k.replace("_", " ") for k, v in rb.items() if v]
                if active:
                    print(f"  {case}: {', '.join(active)}")
                else:
                    print(f"  {case}: no repair needed")


def main():
    parser = argparse.ArgumentParser(description="Analyze OpenFOAM execution results")
    parser.add_argument("--tier1", default=None,
                        help="Path to foam_validate_results.json")
    parser.add_argument("--tier2", default=None,
                        help="Path to foam_run_results.json (repair mode)")
    parser.add_argument("--tier2-raw", default=None,
                        help="Path to foam_run_results_raw.json (raw mode)")
    parser.add_argument("--tier2-compat", default=None,
                        help="Path to foam_run_results_compat.json (compat mode)")
    args = parser.parse_args()

    script_dir = Path(__file__).resolve().parent

    if args.tier1 is None and args.tier2 is None and args.tier2_raw is None and args.tier2_compat is None:
        # Auto-detect
        t1 = script_dir / "foam_validate_results.json"
        t2 = script_dir / "foam_run_results.json"
        t2r = script_dir / "foam_run_results_raw.json"
        t2c = script_dir / "foam_run_results_compat.json"
        if t1.exists():
            args.tier1 = str(t1)
        if t2.exists():
            args.tier2 = str(t2)
        if t2r.exists():
            args.tier2_raw = str(t2r)
        if t2c.exists():
            args.tier2_compat = str(t2c)

    if args.tier1 is None and args.tier2 is None and args.tier2_raw is None and args.tier2_compat is None:
        print("No results files found. Run foam_validate.sh or foam_run.sh first.")
        sys.exit(1)

    if args.tier1:
        analyze_tier1(args.tier1)

    if args.tier2:
        analyze_tier2(args.tier2)

    if args.tier2_raw:
        print("\n" + "=" * 80)
        print("TIER 2 RAW: No-repair execution")
        print("=" * 80)
        analyze_tier2(args.tier2_raw)

    if args.tier2_compat:
        print("\n" + "=" * 80)
        print("TIER 2 COMPAT: Compatibility-only execution (OF11 schema fixes)")
        print("=" * 80)
        analyze_tier2(args.tier2_compat)

    if args.tier2 and args.tier2_raw:
        analyze_dual_protocol(
            args.tier2_raw, args.tier2,
            compat_file=args.tier2_compat)

    print("\n" + "=" * 80)
    print("Done.")


if __name__ == "__main__":
    main()
