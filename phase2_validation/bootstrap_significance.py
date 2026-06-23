"""
Bootstrap confidence intervals + paired significance tests.

Compares ZS-Base vs ZS-PACD (and FS-Base vs FS-Fine) using:
  - Bootstrap 95% CIs on the mean score delta
  - Wilcoxon signed-rank test (paired, non-parametric)
  - Cohen's d effect size
  - Per solver-family group-level tests

Reads evaluation.json (v1) and evaluation_v2.json (v2) from results dirs.

Usage:
    python bootstrap_significance.py
    python bootstrap_significance.py --split test   # restrict to test set
"""

import argparse
import json
import math
import os
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy import stats

from config import (
    EXPERIMENTS, FROZEN_ALPHA, PROMPTS_FILE, SPLIT_DIR,
    SOLVER_TO_FAMILY, SOLVER_FAMILIES,
)


# -- Data loading --------------------------------------------------------------

def load_prompts(path):
    prompts = []
    with open(path) as f:
        for idx, line in enumerate(f):
            obj = json.loads(line)
            obj["id"] = f"p{idx}"
            obj["idx"] = idx
            prompts.append(obj)
    return prompts


def load_split_ids(split_name):
    """Load prompt IDs from a split file. Returns None if no split requested."""
    if split_name is None:
        return None
    path = SPLIT_DIR / f"{split_name}.jsonl"
    if not path.exists():
        print(f"Split file {path} not found. Run split_dev_test.py first.")
        sys.exit(1)
    ids = set()
    with open(path) as f:
        for line in f:
            obj = json.loads(line)
            ids.add(obj["id"])
    return ids


def load_eval(results_dir, version="v1"):
    """Load evaluation scores from a results directory."""
    fname = "evaluation.json" if version == "v1" else "evaluation_v2.json"
    path = results_dir / fname
    if not path.exists():
        return {}
    with open(path) as f:
        data = json.load(f)
    return data  # list of dicts


def get_score(entry, version="v1", metric="score_pct"):
    """Extract score from an evaluation entry."""
    if version == "v1":
        sc = entry.get("score", {})
        if isinstance(sc, dict):
            return sc.get("score_pct", 0.0)
        return float(sc) if sc else 0.0
    else:
        score_key = {
            "physics": "physics_score",
            "structural": "structural_score",
            "combined": "combined_score",
        }.get(metric, "physics_score")
        sc = entry.get(score_key, {})
        if isinstance(sc, dict):
            return sc.get("score_pct", 0.0)
        return float(sc) if sc else 0.0


def build_score_map(eval_data, version, metric="score_pct", alpha=None):
    """Build {prompt_id: score} from evaluation data, optionally filtering by alpha."""
    scores = {}
    for entry in eval_data:
        raw_idx = entry.get("prompt_index", entry.get("prompt_id", entry.get("id", "")))
        pid = f"p{raw_idx}" if not str(raw_idx).startswith("p") else str(raw_idx)
        if alpha is not None:
            entry_alpha = entry.get("alpha")
            if entry_alpha is not None and abs(float(entry_alpha) - alpha) > 0.005:
                continue
        scores[pid] = get_score(entry, version, metric)
    return scores


# -- Statistical methods -------------------------------------------------------

def bootstrap_ci(deltas, n_boot=10000, ci=0.95, seed=42):
    """Bootstrap confidence interval for the mean of deltas."""
    rng = np.random.RandomState(seed)
    n = len(deltas)
    means = np.empty(n_boot)
    for i in range(n_boot):
        sample = rng.choice(deltas, size=n, replace=True)
        means[i] = np.mean(sample)
    lo = np.percentile(means, (1 - ci) / 2 * 100)
    hi = np.percentile(means, (1 + ci) / 2 * 100)
    return float(lo), float(hi), float(np.mean(means))


def cohens_d(deltas):
    """Cohen's d for paired differences (one-sample effect size)."""
    m = np.mean(deltas)
    s = np.std(deltas, ddof=1)
    if s == 0:
        return float("inf") if m != 0 else 0.0
    return float(m / s)


def paired_test(base_scores, pacd_scores, prompt_ids):
    """Run paired Wilcoxon signed-rank test and bootstrap CI."""
    deltas = []
    for pid in prompt_ids:
        if pid in base_scores and pid in pacd_scores:
            deltas.append(pacd_scores[pid] - base_scores[pid])

    deltas = np.array(deltas)
    n = len(deltas)
    mean_delta = float(np.mean(deltas))

    ci_lo, ci_hi, boot_mean = bootstrap_ci(deltas)

    nonzero = deltas[deltas != 0]
    if len(nonzero) >= 10:
        stat, p_value = stats.wilcoxon(nonzero, alternative="two-sided")
    else:
        stat, p_value = float("nan"), float("nan")

    d = cohens_d(deltas)

    return {
        "n": n,
        "mean_delta_pp": mean_delta,
        "bootstrap_95ci": (ci_lo, ci_hi),
        "bootstrap_mean": boot_mean,
        "wilcoxon_stat": float(stat),
        "wilcoxon_p": float(p_value),
        "cohens_d": d,
        "n_positive": int(np.sum(deltas > 0)),
        "n_zero": int(np.sum(deltas == 0)),
        "n_negative": int(np.sum(deltas < 0)),
    }


def print_result(label, r):
    """Pretty-print a paired test result."""
    print(f"\n{'=' * 60}")
    print(f"  {label}")
    print(f"{'=' * 60}")
    print(f"  n = {r['n']}")
    print(f"  Mean Delta = {r['mean_delta_pp']:+.2f} pp")
    ci = r['bootstrap_95ci']
    print(f"  95% Bootstrap CI = [{ci[0]:+.2f}, {ci[1]:+.2f}] pp")
    print(f"  Wilcoxon W = {r['wilcoxon_stat']:.1f}, p = {r['wilcoxon_p']:.4f}")
    print(f"  Cohen's d = {r['cohens_d']:.3f}")
    d = abs(r["cohens_d"])
    size = "large" if d >= 0.8 else "medium" if d >= 0.5 else "small" if d >= 0.2 else "negligible"
    print(f"  Effect size: {size}")
    print(f"  W/T/L = {r['n_positive']}W / {r['n_zero']}T / {r['n_negative']}L")


# -- Main ---------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "test"], default=None,
                        help="Restrict to dev or test split (requires split_dev_test.py first)")
    args = parser.parse_args()

    prompts = load_prompts(PROMPTS_FILE)
    split_ids = load_split_ids(args.split)
    if split_ids:
        prompts = [p for p in prompts if p["id"] in split_ids]
        print(f"Restricted to {args.split} split: {len(prompts)} prompts")
    else:
        print(f"Using all {len(prompts)} prompts")

    prompt_ids = [p["id"] for p in prompts]
    prompt_solver = {p["id"]: p["expected_application"] for p in prompts}

    results = []

    # -- V1 Structural ---------------------------------------------------------

    print("\n" + "=" * 60)
    print("  V1 STRUCTURAL TESTS")
    print("=" * 60)

    zs_base_v1 = load_eval(EXPERIMENTS["zs_base"], "v1")
    zs_pacd_v1 = load_eval(EXPERIMENTS["zs_pacd"], "v1")

    base_map = build_score_map(zs_base_v1, "v1")
    pacd_map = build_score_map(zs_pacd_v1, "v1", alpha=FROZEN_ALPHA["zs_pacd_structural"])

    r = paired_test(base_map, pacd_map, prompt_ids)
    print_result("ZS-Base vs ZS-PACD (a=0.50) -- V1 Structural", r)
    results.append(("ZS v1 structural", r))

    # -- V2 Physics ------------------------------------------------------------

    print("\n" + "=" * 60)
    print("  V2 PHYSICS TESTS")
    print("=" * 60)

    zs_base_v2 = load_eval(EXPERIMENTS["zs_base"], "v2")
    zs_pacd_v2 = load_eval(EXPERIMENTS["zs_pacd"], "v2")

    base_map_phys = build_score_map(zs_base_v2, "v2", "physics")
    pacd_map_phys = build_score_map(zs_pacd_v2, "v2", "physics",
                                     alpha=FROZEN_ALPHA["zs_pacd_physics"])

    r = paired_test(base_map_phys, pacd_map_phys, prompt_ids)
    print_result("ZS-Base vs ZS-PACD (a=0.70) -- V2 Physics", r)
    results.append(("ZS v2 physics", r))

    # -- FS: Base vs Fine (physics) --------------------------------------------

    fs_base_v2 = load_eval(EXPERIMENTS["fs_base"], "v2")
    fs_fine_v2 = load_eval(EXPERIMENTS["fs_fine"], "v2")

    base_map_fs = build_score_map(fs_base_v2, "v2", "physics")
    fine_map_fs = build_score_map(fs_fine_v2, "v2", "physics",
                                   alpha=FROZEN_ALPHA["fs_pacd"])

    r = paired_test(base_map_fs, fine_map_fs, prompt_ids)
    print_result("FS-Base vs FS-Fine (a=0.08) -- V2 Physics", r)
    results.append(("FS v2 physics", r))

    # -- Per solver-family (ZS v1 structural) ----------------------------------

    print("\n" + "=" * 60)
    print("  PER SOLVER-FAMILY (ZS-Base vs ZS-PACD a=0.50, V1)")
    print("=" * 60)

    base_map_all = build_score_map(zs_base_v1, "v1")
    pacd_map_all = build_score_map(zs_pacd_v1, "v1",
                                    alpha=FROZEN_ALPHA["zs_pacd_structural"])

    for family_name in sorted(SOLVER_FAMILIES.keys()):
        family_pids = [pid for pid in prompt_ids
                       if SOLVER_TO_FAMILY.get(prompt_solver.get(pid, ""), "") == family_name]
        if len(family_pids) < 3:
            scores_list = [pacd_map_all.get(pid, 0) - base_map_all.get(pid, 0)
                           for pid in family_pids if pid in base_map_all and pid in pacd_map_all]
            mean_d = np.mean(scores_list) if scores_list else 0.0
            print(f"\n  {family_name} (n={len(family_pids)}): mean Delta = {mean_d:+.2f}pp (too few for test)")
            continue
        r = paired_test(base_map_all, pacd_map_all, family_pids)
        print_result(f"{family_name} (n={len(family_pids)})", r)

    # -- Summary ---------------------------------------------------------------

    print("\n" + "=" * 60)
    print("  SUMMARY")
    print("=" * 60)
    hdr = f"\n  {'Comparison':<45s} {'Delta':>8s} {'95pct CI':>20s} {'p':>8s} {'d':>8s}"
    print(hdr)
    print(f"  {'-' * 89}")
    for label, r in results:
        ci = f"[{r['bootstrap_95ci'][0]:+.2f}, {r['bootstrap_95ci'][1]:+.2f}]"
        p_str = f"{r['wilcoxon_p']:.4f}" if not math.isnan(r["wilcoxon_p"]) else "n/a"
        print(f"  {label:<45s} {r['mean_delta_pp']:+8.2f} {ci:>20s} {p_str:>8s} {r['cohens_d']:+8.3f}")


if __name__ == "__main__":
    main()
