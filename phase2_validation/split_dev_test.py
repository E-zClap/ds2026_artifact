"""
Stratified dev/test split for the 46-prompt benchmark.

Splits prompts into dev (~50%) and test (~50%), stratified by difficulty tier.
Within each tier, prompts are shuffled with a fixed seed and alternately
assigned to dev and test.  Solver-family balance is reported but not enforced
(tiers are small enough that exact balancing is impractical).

Outputs:
    splits/dev.jsonl   – prompts used for alpha selection / method development
    splits/test.jsonl  – held-out evaluation with frozen alpha
    splits/split_report.txt – summary of the split

Usage:
    python split_dev_test.py
"""

import json
import os
import random
from collections import defaultdict
from pathlib import Path

from config import PROMPTS_FILE, SPLIT_DIR, SPLIT_SEED, SOLVER_TO_FAMILY


def load_prompts(path):
    prompts = []
    with open(path) as f:
        for idx, line in enumerate(f):
            obj = json.loads(line)
            obj["id"] = f"p{idx}"
            obj["idx"] = idx
            prompts.append(obj)
    return prompts


def stratified_split(prompts, seed):
    """Split prompts 50/50 stratified by difficulty tier."""
    rng = random.Random(seed)

    by_tier = defaultdict(list)
    for p in prompts:
        by_tier[p["difficulty"]].append(p)

    dev, test = [], []
    for tier in sorted(by_tier.keys()):
        group = by_tier[tier]
        rng.shuffle(group)
        for i, p in enumerate(group):
            if i % 2 == 0:
                dev.append(p)
            else:
                test.append(p)

    dev.sort(key=lambda p: p["idx"])
    test.sort(key=lambda p: p["idx"])
    return dev, test


def write_split(prompts, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        for p in prompts:
            f.write(json.dumps(p) + "\n")


def report(dev, test):
    lines = []
    lines.append(f"Dev: {len(dev)} prompts, Test: {len(test)} prompts\n")

    for label, subset in [("Dev", dev), ("Test", test)]:
        lines.append(f"\n=== {label} ===")

        # By tier
        tier_counts = defaultdict(int)
        for p in subset:
            tier_counts[p["difficulty"]] += 1
        lines.append("  By tier:")
        for tier in sorted(tier_counts.keys()):
            lines.append(f"    {tier:12s}: {tier_counts[tier]}")

        # By solver family
        fam_counts = defaultdict(int)
        for p in subset:
            fam = SOLVER_TO_FAMILY.get(p["expected_application"], "unknown")
            fam_counts[fam] += 1
        lines.append("  By solver family:")
        for fam in sorted(fam_counts.keys()):
            lines.append(f"    {fam:25s}: {fam_counts[fam]}")

        # List prompt IDs
        ids = [p["id"] for p in subset]
        lines.append(f"  IDs: {', '.join(ids)}")

    return "\n".join(lines)


def main():
    prompts = load_prompts(PROMPTS_FILE)
    print(f"Loaded {len(prompts)} prompts from {PROMPTS_FILE}")

    dev, test = stratified_split(prompts, SPLIT_SEED)

    write_split(dev, SPLIT_DIR / "dev.jsonl")
    write_split(test, SPLIT_DIR / "test.jsonl")

    rpt = report(dev, test)
    print(rpt)

    rpt_path = SPLIT_DIR / "split_report.txt"
    with open(rpt_path, "w") as f:
        f.write(rpt)

    print(f"\nWritten: {SPLIT_DIR / 'dev.jsonl'}")
    print(f"Written: {SPLIT_DIR / 'test.jsonl'}")
    print(f"Written: {rpt_path}")


if __name__ == "__main__":
    main()
