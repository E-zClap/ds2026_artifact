"""
Select a stratified subset of prompts for OpenFOAM execution validation.

Picks ~15 prompts covering:
  - At least 1 from easy/medium
  - At least 3 from hard/new
  - At least 5 from extreme1-3
  - At least 4 from extreme4-7
  - All four solver families represented
  - buoyancy, compressible, multiphase, and density-based all included

Reads from the test split if available, otherwise from all prompts.

Usage:
    python select_subset.py
    python select_subset.py --from-split test --n 15
"""

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config import PROMPTS_FILE, SPLIT_DIR, SOLVER_TO_FAMILY, SPLIT_SEED


TIER_GROUPS = {
    "easy_medium":  ["easy", "medium"],
    "hard_new":     ["hard", "new"],
    "extreme_low":  ["extreme1", "extreme2", "extreme3"],
    "extreme_high": ["extreme4", "extreme5", "extreme6", "extreme7"],
}

# Minimum prompts per tier group
MIN_PER_GROUP = {
    "easy_medium": 1,
    "hard_new": 3,
    "extreme_low": 5,
    "extreme_high": 4,
}

# Must-have solver families
REQUIRED_FAMILIES = ["common", "buoyancy_compressible", "density_exotic", "multiphase"]


def load_prompts(path):
    prompts = []
    with open(path) as f:
        for idx, line in enumerate(f):
            obj = json.loads(line)
            obj["id"] = f"p{idx}"
            obj["idx"] = idx
            prompts.append(obj)
    return prompts


def load_split(split_name):
    path = SPLIT_DIR / f"{split_name}.jsonl"
    if not path.exists():
        return None
    ids = set()
    with open(path) as f:
        for line in f:
            ids.add(json.loads(line)["id"])
    return ids


def tier_group(tier):
    for group, tiers in TIER_GROUPS.items():
        if tier in tiers:
            return group
    return "extreme_high"


def select_subset(prompts, n=15, seed=SPLIT_SEED):
    rng = random.Random(seed)

    # Tag each prompt
    for p in prompts:
        p["family"] = SOLVER_TO_FAMILY.get(p["expected_application"], "unknown")
        p["tier_group"] = tier_group(p["difficulty"])

    # Start with mandatory picks: one per required family
    selected_ids = set()
    remaining = list(prompts)

    # Phase 1: ensure each required family is covered
    for fam in REQUIRED_FAMILIES:
        candidates = [p for p in remaining if p["family"] == fam and p["id"] not in selected_ids]
        if candidates:
            pick = rng.choice(candidates)
            selected_ids.add(pick["id"])

    # Phase 2: fill tier-group minimums
    for group, minimum in MIN_PER_GROUP.items():
        already = sum(1 for p in prompts if p["id"] in selected_ids and p["tier_group"] == group)
        needed = minimum - already
        if needed > 0:
            candidates = [p for p in remaining if p["tier_group"] == group and p["id"] not in selected_ids]
            rng.shuffle(candidates)
            for p in candidates[:needed]:
                selected_ids.add(p["id"])

    # Phase 3: fill to target n, preferring diverse solvers
    while len(selected_ids) < n:
        # Count covered solvers
        covered_solvers = set(p["expected_application"] for p in prompts if p["id"] in selected_ids)
        # Prefer uncovered solvers
        uncovered = [p for p in remaining if p["id"] not in selected_ids
                     and p["expected_application"] not in covered_solvers]
        if uncovered:
            pick = rng.choice(uncovered)
        else:
            candidates = [p for p in remaining if p["id"] not in selected_ids]
            if not candidates:
                break
            pick = rng.choice(candidates)
        selected_ids.add(pick["id"])

    subset = [p for p in prompts if p["id"] in selected_ids]
    subset.sort(key=lambda p: p["idx"])
    return subset


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--from-split", default=None, help="Use only prompts from this split")
    parser.add_argument("--n", type=int, default=15, help="Target subset size")
    args = parser.parse_args()

    prompts = load_prompts(PROMPTS_FILE)

    if args.from_split:
        ids = load_split(args.from_split)
        if ids is None:
            print(f"Split '{args.from_split}' not found. Run split_dev_test.py first.")
            return
        prompts = [p for p in prompts if p["id"] in ids]
        print(f"Loaded {len(prompts)} prompts from {args.from_split} split")
    else:
        print(f"Loaded {len(prompts)} prompts (all)")

    subset = select_subset(prompts, n=args.n)

    print(f"\nSelected {len(subset)} prompts for execution validation:\n")
    print(f"  {'ID':<6s} {'Tier':<12s} {'Solver':<30s} {'Family'}")
    print(f"  {'─' * 70}")
    for p in subset:
        fam = SOLVER_TO_FAMILY.get(p["expected_application"], "?")
        print(f"  {p['id']:<6s} {p['difficulty']:<12s} {p['expected_application']:<30s} {fam}")

    # Coverage report
    tg_counts = defaultdict(int)
    fam_counts = defaultdict(int)
    solver_set = set()
    for p in subset:
        tg_counts[tier_group(p["difficulty"])] += 1
        fam_counts[SOLVER_TO_FAMILY.get(p["expected_application"], "?")] += 1
        solver_set.add(p["expected_application"])

    print(f"\n  By tier group:  {dict(tg_counts)}")
    print(f"  By family:      {dict(fam_counts)}")
    print(f"  Solvers ({len(solver_set)}):   {sorted(solver_set)}")

    # Write out
    out_path = Path(__file__).resolve().parent / "execution_subset.jsonl"
    with open(out_path, "w") as f:
        for p in subset:
            f.write(json.dumps({"id": p["id"], "idx": p["idx"],
                                "difficulty": p["difficulty"],
                                "solver": p["expected_application"],
                                "prompt": p["prompt"]}) + "\n")
    print(f"\n  Written to {out_path}")


if __name__ == "__main__":
    main()
