"""
Compare PACD results before and after the log-softmax fix.

Reads evaluation.json from both *_pre_fix (raw-logit bug) and the current
(log-prob fix) directories, then prints a side-by-side diff of scores.

Usage (after re-running the benchmark):
    python compare_pre_post_fix.py
"""

import json
import os
import sys


RESULTS_DIR = "results"

PACD_DIRS = [
    ("fewshot_pacd", "Few-shot + PACD"),
    ("zeroshot_pacd", "Zero-shot + PACD"),
    ("fewshot_pacd_fine", "Few-shot + PACD Fine"),
]

BASELINE_DIRS = [
    ("fewshot_baseline", "Few-shot Baseline"),
    ("zeroshot_baseline", "Zero-shot Baseline"),
]


def load_eval(dirpath):
    """Load evaluation.json, return list of dicts."""
    path = os.path.join(dirpath, "evaluation.json")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def scores_by_prompt_alpha(evals):
    """Return dict[(prompt_index, alpha)] -> score_pct."""
    out = {}
    for e in evals:
        key = (e["prompt_index"], e["alpha"])
        out[key] = e["score"]["score_pct"]
    return out


def avg_by_alpha(evals):
    """Return dict[alpha] -> avg score."""
    from collections import defaultdict
    by_a = defaultdict(list)
    for e in evals:
        by_a[e["alpha"]].append(e["score"]["score_pct"])
    return {a: sum(v) / len(v) for a, v in sorted(by_a.items())}


def print_separator(char="=", width=80):
    print(char * width)


def main():
    # Check pre_fix directories exist
    missing = []
    for dirname, _ in PACD_DIRS:
        pre_dir = os.path.join(RESULTS_DIR, f"{dirname}_pre_fix")
        if not os.path.exists(os.path.join(pre_dir, "evaluation.json")):
            missing.append(f"{dirname}_pre_fix/evaluation.json")
    if missing:
        print("Missing pre-fix evaluations:")
        for m in missing:
            print(f"  {m}")
        print("\nRun the evaluator on pre-fix dirs first:")
        print("  for d in fewshot_pacd_pre_fix zeroshot_pacd_pre_fix fewshot_pacd_fine_pre_fix; do")
        print("    python evaluate_openfoam.py --results-dir ./results/$d")
        print("  done")
        sys.exit(1)

    # Check post-fix directories exist
    missing_post = []
    for dirname, _ in PACD_DIRS:
        post_dir = os.path.join(RESULTS_DIR, dirname)
        if not os.path.exists(os.path.join(post_dir, "evaluation.json")):
            missing_post.append(f"{dirname}/evaluation.json")
    if missing_post:
        print("Missing post-fix evaluations (re-run benchmark first):")
        for m in missing_post:
            print(f"  {m}")
        sys.exit(1)

    # Print baseline scores for reference
    print_separator()
    print("BASELINES (unchanged)")
    print_separator()
    for dirname, label in BASELINE_DIRS:
        evals = load_eval(os.path.join(RESULTS_DIR, dirname))
        if evals:
            scores = [e["score"]["score_pct"] for e in evals]
            avg = sum(scores) / len(scores)
            per_prompt = "  ".join(f'p{e["prompt_index"]}={e["score"]["score_pct"]:.1f}%'
                                   for e in evals)
            print(f"\n  {label}: avg={avg:.1f}%")
            print(f"    {per_prompt}")

    # Compare each PACD experiment
    for dirname, label in PACD_DIRS:
        pre_dir = os.path.join(RESULTS_DIR, f"{dirname}_pre_fix")
        post_dir = os.path.join(RESULTS_DIR, dirname)

        pre_evals = load_eval(pre_dir)
        post_evals = load_eval(post_dir)

        pre_scores = scores_by_prompt_alpha(pre_evals)
        post_scores = scores_by_prompt_alpha(post_evals)

        pre_avg_a = avg_by_alpha(pre_evals)
        post_avg_a = avg_by_alpha(post_evals)

        all_alphas = sorted(set(a for _, a in pre_scores) | set(a for _, a in post_scores))
        all_prompts = sorted(set(p for p, _ in pre_scores) | set(p for p, _ in post_scores))

        print(f"\n\n")
        print_separator()
        print(f"{label}")
        print(f"  Bug: z_exp - alpha * z_ama (raw logits, Z_ama bias)")
        print(f"  Fix: lp_exp - alpha * lp_ama (log-probabilities, no bias)")
        print_separator()

        # Per-alpha average comparison
        print(f"\n  {'Alpha':<10} {'Pre-fix':<12} {'Post-fix':<12} {'Delta':<12} {'Change'}")
        print(f"  {'-'*58}")
        for a in all_alphas:
            pre = pre_avg_a.get(a)
            post = post_avg_a.get(a)
            if pre is not None and post is not None:
                delta = post - pre
                arrow = "BETTER" if delta > 1 else ("WORSE" if delta < -1 else "~same")
                print(f"  a={a:<7.2f} {pre:>8.1f}%    {post:>8.1f}%    {delta:>+7.1f}pp    {arrow}")
            elif pre is not None:
                print(f"  a={a:<7.2f} {pre:>8.1f}%    {'N/A':>8}     {'':>8}    (post-fix missing)")
            else:
                print(f"  a={a:<7.2f} {'N/A':>8}     {post:>8.1f}%    {'':>8}    (pre-fix missing)")

        # Full prompt x alpha grid
        print(f"\n  Per-prompt breakdown (pre -> post):")
        header = f"  {'Prompt':<10}" + "".join(f"{'a='+str(a):<18}" for a in all_alphas)
        print(header)
        print(f"  {'-'*len(header)}")
        for p in all_prompts:
            row = f"  p{p:<9}"
            for a in all_alphas:
                pre = pre_scores.get((p, a))
                post = post_scores.get((p, a))
                if pre is not None and post is not None:
                    delta = post - pre
                    cell = f"{pre:.0f}->{post:.0f}({delta:+.0f})"
                else:
                    cell = "N/A"
                row += f"{cell:<18}"
            print(row)

    # Overall summary
    print(f"\n\n")
    print_separator()
    print("OVERALL SUMMARY")
    print_separator()
    for dirname, label in PACD_DIRS:
        pre_evals = load_eval(os.path.join(RESULTS_DIR, f"{dirname}_pre_fix"))
        post_evals = load_eval(os.path.join(RESULTS_DIR, dirname))
        pre_avg = sum(e["score"]["score_pct"] for e in pre_evals) / len(pre_evals)
        post_avg = sum(e["score"]["score_pct"] for e in post_evals) / len(post_evals)
        delta = post_avg - pre_avg
        print(f"  {label:<30} pre={pre_avg:.1f}%  post={post_avg:.1f}%  delta={delta:+.1f}pp")

    # Verdict
    print(f"\n  Interpretation:")
    print(f"  - If post-fix scores are significantly higher: the bug was masking")
    print(f"    real PACD benefit. Re-evaluate whether PACD helps.")
    print(f"  - If post-fix scores are similar or lower: the negative result is")
    print(f"    genuine -- scale-decayed PACD truly does not help.")
    print(f"  - Compare post-fix PACD averages against baselines to determine")
    print(f"    whether contrastive decoding adds value after the fix.")
    print_separator()


if __name__ == "__main__":
    main()
