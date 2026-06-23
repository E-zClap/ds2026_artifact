"""
Same-Budget Replication Study — Analysis Script.

Reads evaluation results from all model pair × shot count × decoding
conditions and produces:
  - Table 1: Static results
  - Table 2: Prompt effect summary
  - Table 3: PACD effect summary
  - Table 4: Parser and execution outcomes
  - Table 5: Failure taxonomy
  - CSV + Markdown for all tables
  - Statistical tests (bootstrap CI, Wilcoxon, Cohen's d)
  - summary_report.md

Usage:
    python analyze_study.py
    python analyze_study.py --pairs llama qwen_coder
    python analyze_study.py --split test
"""

import argparse
import csv
import json
import math
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy import stats as scipy_stats

# ── Paths ────────────────────────────────────────────────────────────────────

SCRIPT_DIR = Path(__file__).resolve().parent
PHASE1_DIR = SCRIPT_DIR.parent.parent / "phase1_code"
PHASE2_DIR = SCRIPT_DIR.parent.parent / "phase2_validation"
RESULTS_DIR = SCRIPT_DIR / "results"
PROMPTS_FILE = PHASE1_DIR / "prompts.jsonl"
SPLIT_DIR = PHASE2_DIR / "splits"

sys.path.insert(0, str(PHASE1_DIR))
sys.path.insert(0, str(PHASE2_DIR))


# ── Data loading ─────────────────────────────────────────────────────────────

def load_prompts():
    prompts = []
    with open(PROMPTS_FILE) as f:
        for idx, line in enumerate(f):
            obj = json.loads(line)
            obj["id"] = f"p{idx}"
            obj["idx"] = idx
            prompts.append(obj)
    return prompts


def load_split_ids(split_name):
    if split_name is None:
        return None
    split_file = SPLIT_DIR / f"{split_name}.jsonl"
    if not split_file.exists():
        print(f"WARNING: split file {split_file} not found, using all prompts")
        return None
    ids = set()
    with open(split_file) as f:
        for line in f:
            obj = json.loads(line)
            ids.add(obj["id"])
    return ids


def load_evaluation(result_dir, version="v1", run_id=None):
    """Load evaluation.json or evaluation_v2.json from a result directory.

    If run_id is None, loads the base (run 0) file.
    If run_id > 0, loads evaluation_run{N}.json or evaluation_v2_run{N}.json.
    """
    suffix = f"_run{run_id}" if run_id and run_id > 0 else ""
    if version == "v1":
        path = result_dir / f"evaluation{suffix}.json"
    else:
        path = result_dir / f"evaluation_v2{suffix}.json"
    if not path.exists():
        return None
    with open(path) as f:
        return json.load(f)


def detect_run_ids(result_dir):
    """Detect which run IDs have evaluation files in a result directory.

    Returns sorted list of run IDs (0-based). Run 0 = no suffix.
    """
    run_ids = set()
    if not result_dir.is_dir():
        return []
    for f in result_dir.iterdir():
        if f.name == "evaluation.json":
            run_ids.add(0)
        else:
            m = re.match(r"evaluation_run(\d+)\.json", f.name)
            if m:
                run_ids.add(int(m.group(1)))
    return sorted(run_ids)


def parse_result_dir_name(dirname):
    """Parse directory name like '2shot_base' or '0shot_pacd_a0.50' into components."""
    m = re.match(r"(\d+)shot_(base|pacd)(?:_a([\d.]+))?", dirname)
    if not m:
        return None
    return {
        "shot_count": int(m.group(1)),
        "decoding": m.group(2),
        "alpha": float(m.group(3)) if m.group(3) else None,
    }


# ── Score extraction ─────────────────────────────────────────────────────────

def extract_scores(evals_v1, evals_v2, prompt_ids=None):
    """Extract per-prompt scores from evaluation results (single run).

    Returns dict: prompt_index -> {v1_structural, v2_structural, v2_physics, v2_combined}
    """
    scores = {}

    if evals_v1:
        for ev in evals_v1:
            pidx = ev.get("prompt_index")
            pid = f"p{pidx}"
            if prompt_ids and pid not in prompt_ids:
                continue
            if pidx not in scores:
                scores[pidx] = {}
            scores[pidx]["v1_structural"] = ev["score"]["score_pct"]

    if evals_v2:
        for ev in evals_v2:
            pidx = ev.get("prompt_index")
            pid = f"p{pidx}"
            if prompt_ids and pid not in prompt_ids:
                continue
            if pidx not in scores:
                scores[pidx] = {}
            scores[pidx]["v2_structural"] = ev.get("structural_score", {}).get("score_pct", 0)
            scores[pidx]["v2_physics"] = ev.get("physics_score", {}).get("score_pct", 0)
            scores[pidx]["v2_combined"] = ev.get("combined_score", {}).get("score_pct", 0)

    return scores


def extract_multirun_scores(result_dir, prompt_ids=None):
    """Extract per-prompt scores averaged across all available runs.

    Returns:
        scores_mean: dict prompt_index -> {metric: mean_value}
        scores_std:  dict prompt_index -> {metric: std_value}
        n_runs: int
    """
    run_ids = detect_run_ids(result_dir)
    if not run_ids:
        return {}, {}, 0

    # Collect per-run per-prompt scores
    all_run_scores = []  # list of dicts (one per run)
    for rid in run_ids:
        ev_v1 = load_evaluation(result_dir, "v1", rid)
        ev_v2 = load_evaluation(result_dir, "v2", rid)
        scores = extract_scores(ev_v1, ev_v2, prompt_ids)
        all_run_scores.append(scores)

    n_runs = len(all_run_scores)

    # Get all prompt indices across runs
    all_pidx = set()
    for s in all_run_scores:
        all_pidx.update(s.keys())

    metrics = {"v1_structural", "v2_structural", "v2_physics", "v2_combined"}

    scores_mean = {}
    scores_std = {}
    for pidx in sorted(all_pidx):
        scores_mean[pidx] = {}
        scores_std[pidx] = {}
        for m in metrics:
            vals = [s[pidx][m] for s in all_run_scores if pidx in s and m in s[pidx]]
            if vals:
                scores_mean[pidx][m] = float(np.mean(vals))
                scores_std[pidx][m] = float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0

    return scores_mean, scores_std, n_runs


def mean_scores(scores_dict):
    """Compute mean across prompts for each metric."""
    if not scores_dict:
        return {}
    metrics = set()
    for s in scores_dict.values():
        metrics.update(s.keys())

    means = {}
    for m in metrics:
        vals = [s[m] for s in scores_dict.values() if m in s]
        means[m] = np.mean(vals) if vals else 0.0
    return means


def mean_std_scores(scores_mean_dict, scores_std_dict):
    """Compute condition-level mean ± std from per-prompt mean/std."""
    if not scores_mean_dict:
        return {}, {}
    metrics = set()
    for s in scores_mean_dict.values():
        metrics.update(s.keys())

    means = {}
    stds = {}
    for m in metrics:
        mean_vals = [s[m] for s in scores_mean_dict.values() if m in s]
        std_vals = [scores_std_dict.get(pidx, {}).get(m, 0.0)
                    for pidx in scores_mean_dict if m in scores_mean_dict[pidx]]
        means[m] = float(np.mean(mean_vals)) if mean_vals else 0.0
        # Average per-prompt std as the "typical" run-to-run variation
        stds[m] = float(np.mean(std_vals)) if std_vals else 0.0
    return means, stds


# ── Statistical tests ────────────────────────────────────────────────────────

def bootstrap_ci(a, b, n_boot=10000, ci=0.95, seed=42):
    """Bootstrap 95% CI on the mean paired difference (a - b)."""
    rng = np.random.RandomState(seed)
    a, b = np.array(a), np.array(b)
    diffs = a - b
    n = len(diffs)
    boot_means = np.array([rng.choice(diffs, size=n, replace=True).mean()
                           for _ in range(n_boot)])
    lo = np.percentile(boot_means, 100 * (1 - ci) / 2)
    hi = np.percentile(boot_means, 100 * (1 + ci) / 2)
    return float(diffs.mean()), float(lo), float(hi)


def cohens_d(a, b):
    """Compute Cohen's d for paired samples."""
    a, b = np.array(a), np.array(b)
    diff = a - b
    sd = diff.std(ddof=1)
    if sd == 0:
        return 0.0
    return float(diff.mean() / sd)


def paired_test(a, b):
    """Wilcoxon signed-rank test. Returns (statistic, p-value)."""
    a, b = np.array(a), np.array(b)
    diff = a - b
    if np.all(diff == 0):
        return 0.0, 1.0
    try:
        stat, p = scipy_stats.wilcoxon(diff, alternative="two-sided")
        return float(stat), float(p)
    except ValueError:
        return 0.0, 1.0


# ── Table builders ───────────────────────────────────────────────────────────

def build_table1(all_data, prompt_ids=None):
    """Table 1: Static results by model pair × prompt count × decoding."""
    rows = []
    for (pair, shot, dec), (result_dir, alpha) in sorted(all_data.items()):
        scores_mean, scores_std, n_runs = extract_multirun_scores(result_dir, prompt_ids)
        ms, ss = mean_std_scores(scores_mean, scores_std)
        n = len(scores_mean)

        def fmt(metric):
            """Format as 'mean ± std' if multi-run, else just 'mean'."""
            m = round(ms.get(metric, 0), 2)
            s = round(ss.get(metric, 0), 2)
            if n_runs > 1 and s > 0:
                return f"{m} ± {s}"
            return str(m)

        rows.append({
            "model_pair": pair,
            "prompt_count": shot,
            "decoding": dec + (f"(a={alpha:.2f})" if alpha else ""),
            "n_prompts": n,
            "n_runs": n_runs,
            "v1_structural_mean": fmt("v1_structural"),
            "v2_structural_mean": fmt("v2_structural"),
            "v2_physics_mean": fmt("v2_physics"),
        })
    return rows


def build_table2(all_data, prompt_ids=None):
    """Table 2: Prompt effect summary."""
    grouped = defaultdict(dict)  # (pair, decoding_type) -> shot -> {means, stds}
    for (pair, shot, dec), (result_dir, alpha) in all_data.items():
        dec_type = "base" if dec == "base" else "pacd"
        scores_mean, scores_std, n_runs = extract_multirun_scores(result_dir, prompt_ids)
        ms, ss = mean_std_scores(scores_mean, scores_std)
        grouped[(pair, dec_type)][shot] = ms

    rows = []
    for (pair, dec_type), shot_means in sorted(grouped.items()):
        for metric in ["v1_structural", "v2_structural", "v2_physics"]:
            v0 = shot_means.get(0, {}).get(metric, 0)
            v2 = shot_means.get(2, {}).get(metric, 0)
            v4 = shot_means.get(4, {}).get(metric, 0)
            rows.append({
                "model_pair": pair,
                "decoding": dec_type,
                "metric": metric,
                "delta_2shot_minus_0shot": round(v2 - v0, 2),
                "delta_4shot_minus_2shot": round(v4 - v2, 2),
                "delta_4shot_minus_0shot": round(v4 - v0, 2),
            })
    return rows


def build_table3(all_data, prompt_ids=None):
    """Table 3: PACD effect summary."""
    base_scores = {}
    pacd_scores = {}
    for (pair, shot, dec), (result_dir, alpha) in all_data.items():
        scores_mean, scores_std, n_runs = extract_multirun_scores(result_dir, prompt_ids)
        ms, _ = mean_std_scores(scores_mean, scores_std)
        if dec == "base":
            base_scores[(pair, shot)] = ms
        else:
            pacd_scores[(pair, shot)] = ms

    rows = []
    for (pair, shot), base_ms in sorted(base_scores.items()):
        pacd_ms = pacd_scores.get((pair, shot), {})
        for metric in ["v1_structural", "v2_structural", "v2_physics"]:
            delta = pacd_ms.get(metric, 0) - base_ms.get(metric, 0)
            rows.append({
                "model_pair": pair,
                "prompt_count": shot,
                "metric": metric,
                "delta_pacd_minus_base": round(delta, 2),
            })
    return rows


def tier1_parse_check(text):
    """Check if a generated text has 3 extractable files with FoamFile headers and balanced braces."""
    # Reuse logic from evaluate_openfoam.py
    text_clean = re.sub(r'```[\w]*\n?', '', text)  # strip code fences

    # Count FoamFile headers
    foam_headers = re.findall(r'FoamFile\s*\{', text_clean)

    # Count distinct object declarations
    objects = set(re.findall(r'object\s+(\w+)\s*;', text_clean))

    # Check brace balance
    braces_balanced = text_clean.count('{') == text_clean.count('}')

    # Need at least 3 FoamFile blocks and balanced braces
    has_3_files = len(foam_headers) >= 3 or len(objects) >= 3
    return has_3_files and braces_balanced


def build_table4_from_results(all_data):
    """Table 4: Tier-1 parser validation from generated text files."""
    rows = []
    for (pair, shot, dec), (result_dir, alpha) in sorted(all_data.items()):
        run_ids = detect_run_ids(result_dir)
        n_runs = max(len(run_ids), 1)

        # Count parse rate across all runs
        n_total = 0
        n_pass = 0
        if result_dir.is_dir():
            for f in sorted(result_dir.glob("prompt*_alpha*.txt")):
                text = f.read_text(encoding="utf-8", errors="replace")
                if not text.strip():
                    continue
                n_total += 1
                if tier1_parse_check(text):
                    n_pass += 1

        dec_label = dec + (f"(a={alpha:.2f})" if alpha else "")
        parse_rate = round(100 * n_pass / n_total, 1) if n_total > 0 else 0.0
        rows.append({
            "model_pair": pair,
            "prompt_count": shot,
            "decoding": dec_label,
            "n_prompts": n_total,
            "n_runs": n_runs,
            "tier1_parse_rate": parse_rate,
            "tier1_pass": n_pass,
            "tier1_total": n_total,
        })
    return rows


# ── CSV / Markdown output ───────────────────────────────────────────────────

def write_csv(rows, filepath):
    if not rows:
        return
    keys = list(rows[0].keys())
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def rows_to_markdown(rows):
    if not rows:
        return ""
    keys = list(rows[0].keys())
    lines = []
    lines.append("| " + " | ".join(keys) + " |")
    lines.append("| " + " | ".join(["---"] * len(keys)) + " |")
    for row in rows:
        vals = [str(row.get(k, "")) for k in keys]
        lines.append("| " + " | ".join(vals) + " |")
    return "\n".join(lines)


# ── Statistical comparison ──────────────────────────────────────────────────

def run_statistical_tests(all_data, prompt_ids=None):
    """Run paired statistical tests for key comparisons.

    Uses run-averaged per-prompt scores when multiple runs are available.
    """
    results = []

    # Extract per-prompt score arrays for paired tests (averaged across runs)
    def get_prompt_scores(pair, shot, dec, metric):
        for (p, s, d), (result_dir, alpha) in all_data.items():
            if p == pair and s == shot and d == dec:
                scores_mean, _, _ = extract_multirun_scores(result_dir, prompt_ids)
                return {pidx: s.get(metric, 0) for pidx, s in scores_mean.items()}
        return {}

    for pair in set(p for p, _, _ in all_data.keys()):
        for shot in [0, 2, 4]:
            for metric in ["v1_structural", "v2_physics"]:
                base = get_prompt_scores(pair, shot, "base", metric)
                pacd = get_prompt_scores(pair, shot, "pacd", metric)
                common = sorted(set(base.keys()) & set(pacd.keys()))
                if len(common) < 5:
                    continue
                a = [pacd[i] for i in common]
                b = [base[i] for i in common]
                delta, lo, hi = bootstrap_ci(a, b)
                d = cohens_d(a, b)
                _, p_val = paired_test(a, b)
                results.append({
                    "comparison": f"{pair} {shot}shot PACD-Base {metric}",
                    "delta": round(delta, 2),
                    "ci_lo": round(lo, 2),
                    "ci_hi": round(hi, 2),
                    "p_value": round(p_val, 4),
                    "cohens_d": round(d, 3),
                    "n": len(common),
                })

        # Prompt effect tests: 2-shot vs 0-shot within base
        for dec in ["base", "pacd"]:
            for metric in ["v1_structural", "v2_physics"]:
                s0 = get_prompt_scores(pair, 0, dec, metric)
                s2 = get_prompt_scores(pair, 2, dec, metric)
                s4 = get_prompt_scores(pair, 4, dec, metric)

                for (sa, sb, label) in [
                    (s2, s0, "2shot-0shot"),
                    (s4, s2, "4shot-2shot"),
                    (s4, s0, "4shot-0shot"),
                ]:
                    common = sorted(set(sa.keys()) & set(sb.keys()))
                    if len(common) < 5:
                        continue
                    a = [sa[i] for i in common]
                    b = [sb[i] for i in common]
                    delta, lo, hi = bootstrap_ci(a, b)
                    d = cohens_d(a, b)
                    _, p_val = paired_test(a, b)
                    results.append({
                        "comparison": f"{pair} {dec} {label} {metric}",
                        "delta": round(delta, 2),
                        "ci_lo": round(lo, 2),
                        "ci_hi": round(hi, 2),
                        "p_value": round(p_val, 4),
                        "cohens_d": round(d, 3),
                        "n": len(common),
                    })

    # Cross-model comparisons (RQ1): Qwen vs Llama at same condition
    pairs = sorted(set(p for p, _, _ in all_data.keys()))
    if len(pairs) >= 2:
        for shot in [0, 2, 4]:
            for dec in ["base", "pacd"]:
                for metric in ["v1_structural", "v2_physics"]:
                    sa = get_prompt_scores(pairs[0], shot, dec, metric)
                    sb = get_prompt_scores(pairs[1], shot, dec, metric)
                    common = sorted(set(sa.keys()) & set(sb.keys()))
                    if len(common) < 5:
                        continue
                    a = [sb[i] for i in common]  # second pair
                    b = [sa[i] for i in common]  # first pair (reference)
                    delta, lo, hi = bootstrap_ci(a, b)
                    d = cohens_d(a, b)
                    _, p_val = paired_test(a, b)
                    results.append({
                        "comparison": f"{pairs[1]}-vs-{pairs[0]} {shot}shot {dec} {metric}",
                        "delta": round(delta, 2),
                        "ci_lo": round(lo, 2),
                        "ci_hi": round(hi, 2),
                        "p_value": round(p_val, 4),
                        "cohens_d": round(d, 3),
                        "n": len(common),
                    })

    return results


# ── Summary report ───────────────────────────────────────────────────────────

def write_summary_report(t1, t2, t3, stat_results, output_path, n_runs_info=None):
    """Write the Markdown summary report."""
    lines = []
    lines.append("# Same-Budget Replication & Prompt-Ablation Study — Results")
    lines.append("")

    if n_runs_info:
        lines.append(f"**Runs per condition:** {n_runs_info} "
                     "(scores shown as mean ± run-to-run std where applicable)")
        lines.append("")
    lines.append("## Table 1: Static Results")
    lines.append("")
    lines.append(rows_to_markdown(t1))
    lines.append("")
    lines.append("## Table 2: Prompt Effect Summary")
    lines.append("")
    lines.append(rows_to_markdown(t2))
    lines.append("")
    lines.append("## Table 3: PACD Effect Summary")
    lines.append("")
    lines.append(rows_to_markdown(t3))
    lines.append("")
    lines.append("## Statistical Tests")
    lines.append("")
    if stat_results:
        lines.append(rows_to_markdown(stat_results))
    else:
        lines.append("*No statistical tests run (insufficient data).*")
    lines.append("")

    # Interpretation
    lines.append("## Interpretation")
    lines.append("")
    lines.append("### RQ1: Does the main result generalize beyond Llama?")
    lines.append("")
    lines.append("*To be filled after results are available.*")
    lines.append("")
    lines.append("### RQ2: How large is the prompt effect vs PACD effect?")
    lines.append("")

    # Auto-interpret if data is available
    if t2 and t3:
        prompt_deltas = [abs(r["delta_4shot_minus_0shot"])
                         for r in t2 if r["metric"] == "v2_physics"]
        pacd_deltas = [abs(r["delta_pacd_minus_base"])
                       for r in t3 if r["metric"] == "v2_physics"]
        if prompt_deltas and pacd_deltas:
            avg_prompt = np.mean(prompt_deltas)
            avg_pacd = np.mean(pacd_deltas)
            lines.append(f"- Average prompt effect (4-shot vs 0-shot, v2_physics): "
                        f"{avg_prompt:.1f} pp")
            lines.append(f"- Average PACD effect (v2_physics): "
                        f"{avg_pacd:.1f} pp")
            if avg_prompt > avg_pacd:
                lines.append("- **Prompt count is a larger lever than PACD.**")
            else:
                lines.append("- **PACD is a larger lever than prompt count.**")
    lines.append("")
    lines.append("### RQ3: Does 4-shot improve execution outcomes?")
    lines.append("")
    lines.append("*To be filled after execution validation.*")
    lines.append("")
    lines.append("### Does Qwen outperform Llama?")
    lines.append("")
    if t1:
        llama_scores = [r["v2_physics_mean"] for r in t1 if r["model_pair"] == "llama"]
        qwen_scores = [r["v2_physics_mean"] for r in t1 if r["model_pair"] == "qwen_coder"]
        if llama_scores and qwen_scores:
            lines.append(f"- Llama avg v2_physics: {np.mean(llama_scores):.1f}")
            lines.append(f"- Qwen-Coder avg v2_physics: {np.mean(qwen_scores):.1f}")
    lines.append("")
    lines.append("### Does PACD remain mainly a zero-shot text-quality intervention?")
    lines.append("")
    lines.append("*To be filled after execution validation.*")
    lines.append("")

    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Analyze Same-Budget Replication Study results"
    )
    parser.add_argument(
        "--pairs", nargs="+", default=None,
        help="Model pair names to include (default: all found)",
    )
    parser.add_argument(
        "--split", type=str, default=None, choices=["dev", "test"],
        help="Restrict analysis to dev or test split",
    )
    parser.add_argument(
        "--output-dir", type=str, default=None,
        help="Directory for output files (default: study root)",
    )
    args = parser.parse_args()

    output_dir = Path(args.output_dir) if args.output_dir else SCRIPT_DIR
    os.makedirs(output_dir, exist_ok=True)

    prompt_ids = load_split_ids(args.split)
    prompts = load_prompts()

    # Discover experiment results
    all_data = {}  # (pair, shot, dec) -> (result_dir, alpha)

    if not RESULTS_DIR.exists():
        print(f"ERROR: Results directory {RESULTS_DIR} not found")
        print("Run run_study.sh first to generate results.")
        sys.exit(1)

    for pair_dir in sorted(RESULTS_DIR.iterdir()):
        if not pair_dir.is_dir():
            continue
        pair_name = pair_dir.name
        if args.pairs and pair_name not in args.pairs:
            continue

        for exp_dir in sorted(pair_dir.iterdir()):
            if not exp_dir.is_dir():
                continue
            parsed = parse_result_dir_name(exp_dir.name)
            if parsed is None:
                continue
            key = (pair_name, parsed["shot_count"], parsed["decoding"])
            all_data[key] = (exp_dir, parsed["alpha"])

    if not all_data:
        print("No experiment results found.")
        print(f"Expected results in: {RESULTS_DIR}/<pair>/<shot>shot_<decoding>/")
        sys.exit(1)

    print(f"Found {len(all_data)} experiment conditions:")
    for k in sorted(all_data.keys()):
        print(f"  {k[0]:15s} {k[1]}shot {k[2]:5s}")

    # Detect n_runs across conditions
    all_n_runs = set()
    for (pair, shot, dec), (result_dir, alpha) in all_data.items():
        rids = detect_run_ids(result_dir)
        if rids:
            all_n_runs.add(len(rids))
    max_runs = max(all_n_runs) if all_n_runs else 1
    n_runs_str = str(max_runs) if len(all_n_runs) == 1 else f"{min(all_n_runs)}-{max(all_n_runs)}"
    print(f"  Runs detected: {n_runs_str}")

    # Build tables
    print("\nBuilding Table 1: Static results...")
    t1 = build_table1(all_data, prompt_ids)
    write_csv(t1, output_dir / "static_results.csv")

    print("Building Table 2: Prompt effect...")
    t2 = build_table2(all_data, prompt_ids)
    write_csv(t2, output_dir / "prompt_effect.csv")

    print("Building Table 3: PACD effect...")
    t3 = build_table3(all_data, prompt_ids)
    write_csv(t3, output_dir / "pacd_effect.csv")

    print("Building Table 4: Tier-1 parse validation...")
    t4 = build_table4_from_results(all_data)
    write_csv(t4, output_dir / "execution_results.csv")

    # Statistical tests
    print("Running statistical tests...")
    stat_results = run_statistical_tests(all_data, prompt_ids)
    if stat_results:
        write_csv(stat_results, output_dir / "statistical_tests.csv")

    # Summary report
    print("Writing summary report...")
    write_summary_report(t1, t2, t3, stat_results, output_dir / "summary_report.md",
                         n_runs_info=n_runs_str if max_runs > 1 else None)

    print(f"\nAll outputs written to: {output_dir}")
    print("  static_results.csv")
    print("  prompt_effect.csv")
    print("  pacd_effect.csv")
    print("  execution_results.csv")
    if stat_results:
        print("  statistical_tests.csv")
    print("  summary_report.md")


if __name__ == "__main__":
    main()
