"""
Tiny Alpha Sweep for New Model Families.

For Qwen (or other new) pairs, runs a dev-only sweep over {0.05, 0.1, 0.3, 0.5}
to find the best alpha.  Uses only the dev split to avoid test contamination.

Usage:
    python run_alpha_sweep.py --pair qwen_coder [--shots 0 2 4]

Outputs per pair:
    alpha_sweep_results.json   – full grid of (alpha, shot, metric) scores
    best_alphas.json           – selected alpha per shot count
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from study_config import (
    MODEL_PAIRS, ALPHA_TINY_SWEEP, PHASE1_DIR, SPLIT_DIR, RESULTS_DIR,
    GENERATION_KWARGS,
)

SWEEP_DIR = Path(__file__).resolve().parent / "alpha_sweep"


def load_dev_prompts_file() -> Path:
    """Create a temporary prompts file containing only dev-split prompts."""
    dev_file = SPLIT_DIR / "dev.jsonl"
    # Load dev indices
    dev_indices = set()
    with open(dev_file) as f:
        for line in f:
            entry = json.loads(line)
            dev_indices.add(entry.get("prompt_index", entry.get("index")))

    # Load full prompts and filter to dev
    all_prompts = []
    with open(PHASE1_DIR / "prompts.jsonl") as f:
        for i, line in enumerate(f):
            if i in dev_indices:
                all_prompts.append(line.strip())

    # Write filtered prompts
    dev_prompts_file = SWEEP_DIR / "dev_prompts.jsonl"
    dev_prompts_file.parent.mkdir(parents=True, exist_ok=True)
    with open(dev_prompts_file, "w") as f:
        for p in all_prompts:
            f.write(p + "\n")

    print(f"Dev prompts: {len(all_prompts)} (from {len(dev_indices)} dev indices)")
    return dev_prompts_file


def run_one(pair_name: str, shot: int, alpha: float, dev_prompts_file: Path) -> Path:
    """Run generation + evaluation for one (pair, shot, alpha) on dev only."""
    mp = MODEL_PAIRS[pair_name]
    tag = f"sweep_a{alpha:.2f}_{shot}shot"
    out_dir = SWEEP_DIR / pair_name / tag
    out_dir.mkdir(parents=True, exist_ok=True)

    # Build command
    cmd = [
        sys.executable, str(PHASE1_DIR / "generate_openfoam.py"),
        "--expert-model", mp.expert,
        "--amateur-model", mp.amateur,
        "--alpha", str(alpha),
        "--output-dir", str(out_dir),
        "--prompt-file", str(dev_prompts_file),
        "--max-new-tokens", str(GENERATION_KWARGS["max_new_tokens"]),
    ]

    if shot == 2:
        cmd.append("--fewshot")
    elif shot == 4:
        cmd.extend(["--fewshot-4shot", "--n-shot", "4"])
    # shot == 0: no fewshot flag

    print(f"  Running: {tag} ...")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"    WARNING: generation failed for {tag}")
        print(f"    stderr: {result.stderr[:500]}")

    # Run V2 evaluation
    eval_cmd = [
        sys.executable, str(PHASE1_DIR / "evaluate_openfoam_v2.py"),
        "--results-dir", str(out_dir),
        "--prompts", str(PHASE1_DIR / "prompts.jsonl"),
        "--output", str(out_dir / "evaluation_v2.json"),
    ]
    subprocess.run(eval_cmd, capture_output=True, text=True)

    return out_dir


def read_score(out_dir: Path) -> dict:
    """Read V2 evaluation scores from a sweep run."""
    eval_file = out_dir / "evaluation_v2.json"
    if not eval_file.exists():
        return {"v2_structural": 0.0, "v2_physics": 0.0, "combined": 0.0}

    with open(eval_file) as f:
        data = json.load(f)

    summary = data.get("summary", data)
    v2_struct = summary.get("mean_structural_score", 0.0)
    v2_phys = summary.get("mean_physics_score", 0.0)
    return {
        "v2_structural": v2_struct,
        "v2_physics": v2_phys,
        "combined": 0.5 * v2_struct + 0.5 * v2_phys,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pair", required=True, help="Model pair name")
    parser.add_argument("--shots", nargs="+", type=int, default=[0, 2, 4])
    parser.add_argument("--alphas", nargs="+", type=float, default=ALPHA_TINY_SWEEP)
    args = parser.parse_args()

    if args.pair not in MODEL_PAIRS:
        sys.exit(f"Unknown pair: {args.pair}. Available: {list(MODEL_PAIRS.keys())}")

    dev_prompts_file = load_dev_prompts_file()

    all_results = {}
    best_alphas = {}

    for shot in args.shots:
        all_results[shot] = {}
        best_alpha, best_combined = None, -1.0

        for alpha in args.alphas:
            out_dir = run_one(args.pair, shot, alpha, dev_prompts_file)
            scores = read_score(out_dir)
            all_results[shot][alpha] = scores
            print(f"    alpha={alpha:.2f}, "
                  f"struct={scores['v2_structural']:.3f}, "
                  f"phys={scores['v2_physics']:.3f}, "
                  f"combined={scores['combined']:.3f}")

            if scores["combined"] > best_combined:
                best_combined = scores["combined"]
                best_alpha = alpha

        best_alphas[shot] = {"alpha": best_alpha, "combined": best_combined}
        print(f"  → Best for {shot}-shot: alpha={best_alpha}, combined={best_combined:.3f}")

    # Save results
    SWEEP_DIR.mkdir(parents=True, exist_ok=True)
    with open(SWEEP_DIR / f"{args.pair}_sweep_results.json", "w") as f:
        json.dump({"pair": args.pair, "grid": all_results}, f, indent=2)

    with open(SWEEP_DIR / f"{args.pair}_best_alphas.json", "w") as f:
        json.dump(best_alphas, f, indent=2)

    print(f"\nSaved to {SWEEP_DIR / args.pair}_*.json")
    print("\nBest alphas:")
    for shot, info in best_alphas.items():
        print(f"  {shot}-shot: alpha = {info['alpha']}")


if __name__ == "__main__":
    main()
