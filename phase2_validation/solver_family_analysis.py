"""
Formal solver-family heterogeneity analysis.

Tests the hypothesis:
    "PACD helps most when prompts require rarer, domain-specific solver/scheme
     choices and hurts when expert confidence is already fragile."

Groups prompts into:
    common              – simpleFoam, pimpleFoam, icoFoam, pisoFoam
    buoyancy_compressible – buoyantPimple/Boussinesq, rhoSimple/rhoPimple
    density_exotic      – rhoCentralFoam, sonicFoam, compressibleInterFoam,
                          interPhaseChangeFoam
    multiphase          – interFoam

Reports per-group:
    - Mean scores (baseline and PACD)
    - Mean delta and 95% bootstrap CI
    - Wilcoxon test within each group
    - Kruskal-Wallis test across groups

Usage:
    python solver_family_analysis.py
    python solver_family_analysis.py --split test
"""

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy import stats

from config import (
    EXPERIMENTS, FROZEN_ALPHA, PROMPTS_FILE, SPLIT_DIR,
    SOLVER_FAMILIES, SOLVER_TO_FAMILY,
)
from bootstrap_significance import (
    load_prompts, load_split_ids, load_eval,
    build_score_map, bootstrap_ci, cohens_d,
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "test"], default=None)
    parser.add_argument("--evaluator", choices=["v1", "v2"], default="v1")
    parser.add_argument("--metric", default="score_pct",
                        help="For v2: physics, structural, or combined")
    args = parser.parse_args()

    prompts = load_prompts(PROMPTS_FILE)
    split_ids = load_split_ids(args.split)
    if split_ids:
        prompts = [p for p in prompts if p["id"] in split_ids]
        print(f"Using {args.split} split: {len(prompts)} prompts")
    else:
        print(f"Using all {len(prompts)} prompts")

    prompt_ids = [p["id"] for p in prompts]
    prompt_solver = {p["id"]: p["expected_application"] for p in prompts}

    # Choose alpha and experiment based on evaluator
    if args.evaluator == "v1":
        alpha = FROZEN_ALPHA["zs_pacd_structural"]
        base_data = load_eval(EXPERIMENTS["zs_base"], "v1")
        pacd_data = load_eval(EXPERIMENTS["zs_pacd"], "v1")
        base_map = build_score_map(base_data, "v1")
        pacd_map = build_score_map(pacd_data, "v1", alpha=alpha)
        metric_label = "V1 Structural"
    else:
        alpha = FROZEN_ALPHA["zs_pacd_physics"]
        metric = args.metric if args.metric != "score_pct" else "physics"
        base_data = load_eval(EXPERIMENTS["zs_base"], "v2")
        pacd_data = load_eval(EXPERIMENTS["zs_pacd"], "v2")
        base_map = build_score_map(base_data, "v2", metric)
        pacd_map = build_score_map(pacd_data, "v2", metric, alpha=alpha)
        metric_label = f"V2 {metric.title()}"

    # ── Group prompts by solver family ───────────────────────────────────

    groups = defaultdict(list)
    for pid in prompt_ids:
        solver = prompt_solver.get(pid, "")
        family = SOLVER_TO_FAMILY.get(solver, "unknown")
        groups[family].append(pid)

    print(f"\nEvaluator: {metric_label}, α = {alpha}")
    print(f"{'=' * 80}")

    all_deltas_by_group = {}

    for family in sorted(groups.keys()):
        pids = groups[family]
        deltas = []
        base_scores, pacd_scores = [], []
        for pid in pids:
            if pid in base_map and pid in pacd_map:
                b = base_map[pid]
                p = pacd_map[pid]
                deltas.append(p - b)
                base_scores.append(b)
                pacd_scores.append(p)

        deltas = np.array(deltas)
        n = len(deltas)
        all_deltas_by_group[family] = deltas

        solvers_in_group = sorted(set(prompt_solver[pid] for pid in pids))

        print(f"\n{'─' * 80}")
        print(f"  {family.upper()} (n={n})")
        print(f"  Solvers: {', '.join(solvers_in_group)}")
        print(f"{'─' * 80}")
        print(f"  Base mean:  {np.mean(base_scores):.1f}%")
        print(f"  PACD mean:  {np.mean(pacd_scores):.1f}%")
        print(f"  Mean Δ:     {np.mean(deltas):+.2f} pp")

        if n >= 5:
            ci_lo, ci_hi, _ = bootstrap_ci(deltas)
            print(f"  95% CI:     [{ci_lo:+.2f}, {ci_hi:+.2f}] pp")

        if n >= 5:
            nonzero = deltas[deltas != 0]
            if len(nonzero) >= 5:
                stat, p = stats.wilcoxon(nonzero)
                print(f"  Wilcoxon:   W={stat:.1f}, p={p:.4f}")
            else:
                print(f"  Wilcoxon:   insufficient non-zero pairs")

        d = cohens_d(deltas) if n >= 2 else float("nan")
        print(f"  Cohen's d:  {d:+.3f}")

        pos = np.sum(deltas > 0)
        zero = np.sum(deltas == 0)
        neg = np.sum(deltas < 0)
        print(f"  W/T/L:      {int(pos)}W / {int(zero)}T / {int(neg)}L")

    # ── Cross-group comparison (Kruskal-Wallis) ──────────────────────────

    print(f"\n{'=' * 80}")
    print(f"  CROSS-GROUP COMPARISON (Kruskal-Wallis on deltas)")
    print(f"{'=' * 80}")

    valid_groups = {k: v for k, v in all_deltas_by_group.items() if len(v) >= 3}
    if len(valid_groups) >= 2:
        group_arrays = list(valid_groups.values())
        H, p = stats.kruskal(*group_arrays)
        print(f"  H = {H:.3f}, p = {p:.4f}")
        if p < 0.05:
            print(f"  → Significant heterogeneity across solver families (p < 0.05)")
        else:
            print(f"  → No significant heterogeneity (p >= 0.05)")
    else:
        print("  Not enough groups with n >= 3")

    # ── Pairwise: buoyancy_compressible vs density_exotic ────────────────

    if "buoyancy_compressible" in all_deltas_by_group and "density_exotic" in all_deltas_by_group:
        bc = all_deltas_by_group["buoyancy_compressible"]
        de = all_deltas_by_group["density_exotic"]
        if len(bc) >= 3 and len(de) >= 3:
            U, p = stats.mannwhitneyu(bc, de, alternative="greater")
            print(f"\n  Buoyancy/Compressible vs Density/Exotic (one-sided):")
            print(f"  Mann-Whitney U = {U:.1f}, p = {p:.4f}")
            print(f"  Buoyancy/Comp mean Δ = {np.mean(bc):+.2f} pp")
            print(f"  Density/Exotic mean Δ = {np.mean(de):+.2f} pp")


if __name__ == "__main__":
    main()
