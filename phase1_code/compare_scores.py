"""Extract post-fix scores and compare against pre-fix report values."""
import json

# Pre-fix scores from benchmark_analysis.md (raw-logit bug, complete data)
# These are the scores recorded in the report before the log-softmax fix.
PRE = {
    "fewshot_pacd": {
        (0, 0.10): 93.2, (0, 0.30): 95.5, (0, 0.50): 97.7, (0, 0.70): 93.2, (0, 1.00): 97.7,
        (1, 0.10): 95.5, (1, 0.30): 97.7, (1, 0.50): 95.5, (1, 0.70): 97.7, (1, 1.00): 97.7,
        (2, 0.10): 95.5, (2, 0.30): 84.1, (2, 0.50): 84.1, (2, 0.70): 86.4, (2, 1.00): 86.4,
        (3, 0.10): 97.7, (3, 0.30): 95.5, (3, 0.50): 95.5, (3, 0.70): 95.5, (3, 1.00): 95.5,
        (4, 0.10): 80.0, (4, 0.30): 84.0, (4, 0.50): 80.4, (4, 0.70): 78.6, (4, 1.00): 78.6,
        (5, 0.10): 95.5, (5, 0.30): 95.5, (5, 0.50): 93.2, (5, 0.70): 95.5, (5, 1.00): 95.5,
    },
    "zeroshot_pacd": {
        (0, 0.10): 37.5, (0, 0.30): 25.0, (0, 0.50): 37.5, (0, 0.70): 37.5, (0, 1.00): 55.6,
        (1, 0.10): 25.0, (1, 0.30): 25.0, (1, 0.50): 12.5, (1, 0.70): 12.5, (1, 1.00): 50.0,
        (2, 0.10): 45.5, (2, 0.30): 50.0, (2, 0.50): 50.0, (2, 0.70): 37.5, (2, 1.00): 25.0,
        (3, 0.10): 37.5, (3, 0.30): 25.0, (3, 0.50): 37.5, (3, 0.70): 37.5, (3, 1.00): 25.0,
        (4, 0.10): 37.5, (4, 0.30): 37.5, (4, 0.50): 37.5, (4, 0.70): 37.5, (4, 1.00): 25.0,
        (5, 0.10): None, (5, 0.30): None, (5, 0.50): None, (5, 0.70): None, (5, 1.00): 25.0,
    },
    "fewshot_pacd_fine": {
        (0, 0.02): 97.7, (0, 0.05): 98.1, (0, 0.08): 95.5,
        (1, 0.02): 97.7, (1, 0.05): 97.7, (1, 0.08): 97.7,
        (2, 0.02): 95.5, (2, 0.05): 95.5, (2, 0.08): 90.9,
        (3, 0.02): 95.5, (3, 0.05): 97.7, (3, 0.08): 97.7,
        (4, 0.02): 93.2, (4, 0.05): 90.9, (4, 0.08): 90.5,
        (5, 0.02): 97.7, (5, 0.05): 97.7, (5, 0.08): 95.5,
    },
}

BASELINES = {
    "fewshot_baseline": {0: 97.7, 1: 97.7, 2: 95.5, 3: 95.5, 4: 93.2, 5: 95.5},
    "zeroshot_baseline": {0: 37.5, 1: 68.8, 2: 25.0, 3: 74.0, 4: 37.5, 5: 25.0},
}

LABELS = {
    "fewshot_pacd": "Few-shot + PACD",
    "zeroshot_pacd": "Zero-shot + PACD",
    "fewshot_pacd_fine": "Few-shot + PACD Fine",
}

# Load post-fix evaluations
post = {}
for d in ["fewshot_pacd", "zeroshot_pacd", "fewshot_pacd_fine"]:
    with open(f"results/{d}/evaluation.json", encoding="utf-8") as f:
        evals = json.load(f)
    post[d] = {}
    for e in evals:
        post[d][(e["prompt_index"], e["alpha"])] = e["score"]["score_pct"]

# Print baselines for reference
print("=" * 85)
print("BASELINES (unchanged, no contrastive decoding)")
print("=" * 85)
for bname, bscores in BASELINES.items():
    avg = sum(bscores.values()) / len(bscores)
    per = "  ".join(f"p{k}={v:.1f}%" for k, v in sorted(bscores.items()))
    print(f"  {bname}: avg={avg:.1f}%  [{per}]")

# Compare each experiment
for d in ["fewshot_pacd", "zeroshot_pacd", "fewshot_pacd_fine"]:
    pre_scores = PRE[d]
    post_scores = post[d]
    all_keys = sorted(set(pre_scores) | set(post_scores))
    alphas = sorted(set(a for _, a in all_keys))

    print(f"\n\n{'=' * 85}")
    print(f"{LABELS[d]}")
    print(f"  Pre-fix:  z_exp - alpha * z_ama   (raw logits -- Z_ama bias)")
    print(f"  Post-fix: lp_exp - alpha * lp_ama  (log-probs -- correct)")
    print(f"{'=' * 85}")

    # Per-alpha averages
    print(f"\n  {'Alpha':<8} {'Pre-fix':>10} {'Post-fix':>10} {'Delta':>10}  {'Verdict'}")
    print(f"  {'-' * 55}")
    for a in alphas:
        pre_vals = [pre_scores.get((p, a)) for p in range(6) if pre_scores.get((p, a)) is not None]
        post_vals = [post_scores.get((p, a)) for p in range(6) if post_scores.get((p, a)) is not None]
        if pre_vals and post_vals:
            pre_avg = sum(pre_vals) / len(pre_vals)
            post_avg = sum(post_vals) / len(post_vals)
            delta = post_avg - pre_avg
            verdict = "BETTER" if delta > 1 else ("WORSE" if delta < -1 else "~same")
            print(f"  a={a:<5.2f} {pre_avg:>8.1f}%  {post_avg:>8.1f}%  {delta:>+8.1f}pp  {verdict}")

    # Full grid
    print(f"\n  Per-prompt x alpha (pre -> post, delta):")
    hdr = f"  {'':>5}" + "".join(f"  a={a:<5.2f}          " for a in alphas)
    print(hdr)
    for p in range(6):
        row = f"  p{p}   "
        for a in alphas:
            pre = pre_scores.get((p, a))
            pst = post_scores.get((p, a))
            if pre is not None and pst is not None:
                d2 = pst - pre
                cell = f"{pre:.0f}->{pst:.0f}({d2:+.0f})"
            elif pst is not None:
                cell = f"N/A->{pst:.0f}"
            else:
                cell = "N/A"
            row += f"{cell:<20}"
        print(row)

    # Compare best-alpha vs baseline
    baseline_key = "fewshot_baseline" if "fewshot" in d else "zeroshot_baseline"
    baseline = BASELINES[baseline_key]
    print(f"\n  Best post-fix alpha vs {baseline_key}:")
    for p in range(6):
        p_scores = {a: post_scores.get((p, a)) for a in alphas if post_scores.get((p, a)) is not None}
        if p_scores:
            best_a = max(p_scores, key=p_scores.get)
            best_s = p_scores[best_a]
            bl = baseline[p]
            delta = best_s - bl
            verdict = "WINS" if delta > 0.5 else ("LOSES" if delta < -0.5 else "TIE")
            print(f"    p{p}: baseline={bl:.1f}%  best_pacd={best_s:.1f}% (a={best_a:.2f})  delta={delta:+.1f}pp  {verdict}")

# Grand summary
print(f"\n\n{'=' * 85}")
print("GRAND SUMMARY")
print(f"{'=' * 85}")
for d in ["fewshot_pacd", "zeroshot_pacd", "fewshot_pacd_fine"]:
    pre_all = [v for v in PRE[d].values() if v is not None]
    post_all = list(post[d].values())
    pre_avg = sum(pre_all) / len(pre_all) if pre_all else 0
    post_avg = sum(post_all) / len(post_all) if post_all else 0
    delta = post_avg - pre_avg
    print(f"  {LABELS[d]:<25} pre={pre_avg:.1f}%  post={post_avg:.1f}%  delta={delta:+.1f}pp")

print(f"\n  Interpretation:")
print(f"  - Large positive deltas = bug was masking real PACD benefit")
print(f"  - Small/zero deltas = negative result is genuine")
print(f"  - Negative deltas = pre-fix bug was accidentally helping (unlikely)")
print(f"{'=' * 85}")
