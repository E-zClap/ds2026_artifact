"""
Same-Budget Replication Study — Figure Generation.

Generates publication-ready figures:
  1. Grouped bar chart: static scores across 0/2/4-shot
  2. Grouped bar chart: parser & execution rates across 0/2/4-shot
  3. Prompt-effect vs PACD-effect comparison plot
  4. Failure taxonomy plot

Usage:
    python generate_figures.py
    python generate_figures.py --split test
"""

import argparse
import csv
import json
import os
import re
import sys
from pathlib import Path

import numpy as np

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.ticker as mticker
    HAS_MPL = True
except ImportError:
    HAS_MPL = False
    print("WARNING: matplotlib not found; skipping figure generation")

SCRIPT_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = SCRIPT_DIR / "figures"


def load_csv(path):
    rows = []
    if not path.exists():
        return rows
    with open(path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(row)
    return rows


def safe_float(val, default=0.0):
    try:
        return float(val)
    except (ValueError, TypeError):
        return default


# ── Style ────────────────────────────────────────────────────────────────────

COLORS = {
    "llama_base":       "#1f77b4",
    "llama_pacd":       "#aec7e8",
    "qwen_coder_base":  "#ff7f0e",
    "qwen_coder_pacd":  "#ffbb78",
    "qwen_general_base":"#2ca02c",
    "qwen_general_pacd":"#98df8a",
}

def setup_style():
    if not HAS_MPL:
        return
    plt.rcParams.update({
        "font.size": 10,
        "font.family": "serif",
        "axes.labelsize": 11,
        "axes.titlesize": 12,
        "legend.fontsize": 9,
        "xtick.labelsize": 9,
        "ytick.labelsize": 9,
        "figure.dpi": 150,
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
    })


# ── Figure 1: Static scores grouped bar chart ───────────────────────────────

def fig1_static_scores(static_results):
    """Grouped bar chart of static scores across 0/2/4-shot."""
    if not HAS_MPL or not static_results:
        return

    # Group: pair x decoding -> shot -> metric values
    groups = {}
    for row in static_results:
        pair = row["model_pair"]
        dec = row["decoding"].split("(")[0].strip()  # "base" or "pacd"
        shot = int(row["prompt_count"])
        key = f"{pair}_{dec}"
        if key not in groups:
            groups[key] = {}
        groups[key][shot] = {
            "v1": safe_float(row["v1_structural_mean"]),
            "v2_struct": safe_float(row["v2_structural_mean"]),
            "v2_phys": safe_float(row["v2_physics_mean"]),
        }

    shots = [0, 2, 4]
    metrics = ["v1", "v2_struct", "v2_phys"]
    metric_labels = ["V1 Structural", "V2 Structural", "V2 Physics"]

    for mi, (metric, mlabel) in enumerate(zip(metrics, metric_labels)):
        fig, ax = plt.subplots(figsize=(8, 4.5))

        group_names = sorted(groups.keys())
        n_groups = len(group_names)
        n_shots = len(shots)
        bar_width = 0.7 / n_groups
        x = np.arange(n_shots)

        for gi, gname in enumerate(group_names):
            vals = [groups[gname].get(s, {}).get(metric, 0) for s in shots]
            color = COLORS.get(gname, f"C{gi}")
            label = gname.replace("_", " ").title()
            offset = (gi - n_groups / 2 + 0.5) * bar_width
            ax.bar(x + offset, vals, bar_width * 0.9, label=label, color=color)

        ax.set_xlabel("Prompt Count (n-shot)")
        ax.set_ylabel(f"{mlabel} Score (%)")
        ax.set_title(f"{mlabel} Scores by Model Pair and Prompt Count")
        ax.set_xticks(x)
        ax.set_xticklabels([f"{s}-shot" for s in shots])
        ax.set_ylim(0, 100)
        ax.legend(loc="lower right", ncol=2)
        ax.grid(axis="y", alpha=0.3)

        for fmt in ["png", "pdf"]:
            fig.savefig(OUTPUT_DIR / f"fig1_{metric}_scores.{fmt}")
        plt.close(fig)


# ── Figure 2: Tier-1 parse rates ─────────────────────────────────────────────

def fig2_execution_rates(exec_results):
    """Grouped bar chart of Tier-1 parse rates by model pair and prompt count."""
    if not HAS_MPL or not exec_results:
        return

    groups = {}
    for row in exec_results:
        pair = row["model_pair"]
        dec = row["decoding"].split("(")[0].strip()
        shot = int(row["prompt_count"])
        n = int(row.get("n_prompts", 0))
        if n == 0:
            continue  # skip empty conditions (e.g. failed PACD)
        key = f"{pair}_{dec}"
        if key not in groups:
            groups[key] = {}
        groups[key][shot] = safe_float(row.get("tier1_parse_rate", 0))

    if not groups:
        print("  (no parse data, skipping fig2)")
        return

    shots = [0, 2, 4]

    fig, ax = plt.subplots(figsize=(8, 5))

    group_names = sorted(groups.keys())
    n_groups = len(group_names)
    bar_width = 0.7 / max(n_groups, 1)
    x = np.arange(len(shots))

    for gi, gname in enumerate(group_names):
        vals = [groups[gname].get(s, 0) for s in shots]
        color = COLORS.get(gname, f"C{gi}")
        label = gname.replace("_", " ").title()
        offset = (gi - n_groups / 2 + 0.5) * bar_width
        bars = ax.bar(x + offset, vals, bar_width * 0.9, label=label, color=color)
        # Add value labels on bars
        for bar, val in zip(bars, vals):
            if val > 0:
                ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1,
                        f"{val:.0f}%", ha="center", va="bottom", fontsize=7)

    ax.set_xlabel("Prompt Count")
    ax.set_ylabel("Tier-1 Parse Rate (%)")
    ax.set_title("Tier-1 Parse Rate (≥3 FoamFile blocks, balanced braces)")
    ax.set_xticks(x)
    ax.set_xticklabels([f"{s}-shot" for s in shots])
    ax.set_ylim(0, 115)
    ax.grid(axis="y", alpha=0.3)
    ax.legend(loc="lower right", fontsize=8)
    fig.tight_layout()

    for fmt in ["png", "pdf"]:
        fig.savefig(OUTPUT_DIR / f"fig2_execution_rates.{fmt}",
                    dpi=300, bbox_inches="tight")
    plt.close(fig)


# ── Figure 3: Prompt-effect vs PACD-effect comparison ────────────────────────

def fig3_effect_comparison(prompt_effect, pacd_effect):
    """Scatter/bar comparing prompt effect magnitude vs PACD effect magnitude."""
    if not HAS_MPL or not prompt_effect or not pacd_effect:
        return

    fig, ax = plt.subplots(figsize=(8, 5))

    pairs = sorted(set(r["model_pair"] for r in prompt_effect))
    metrics = ["v1_structural", "v2_structural", "v2_physics"]
    metric_labels = {"v1_structural": "V1", "v2_structural": "V2-S", "v2_physics": "V2-P"}

    x_labels = []
    prompt_vals = []
    pacd_vals = []

    for pair in pairs:
        for metric in metrics:
            # Prompt effect: 4-shot vs 0-shot, base decoding
            pe_rows = [r for r in prompt_effect
                       if r["model_pair"] == pair and r["metric"] == metric
                       and r["decoding"] == "base"]
            pe = safe_float(pe_rows[0]["delta_4shot_minus_0shot"]) if pe_rows else 0

            # PACD effect: 2-shot (primary condition)
            pa_rows = [r for r in pacd_effect
                       if r["model_pair"] == pair and r["metric"] == metric
                       and str(r["prompt_count"]) == "2"]
            pa = safe_float(pa_rows[0]["delta_pacd_minus_base"]) if pa_rows else 0

            x_labels.append(f"{pair}\n{metric_labels[metric]}")
            prompt_vals.append(pe)
            pacd_vals.append(pa)

    x = np.arange(len(x_labels))
    width = 0.35

    ax.bar(x - width/2, prompt_vals, width, label="Prompt Effect (4s-0s)",
           color="#1f77b4", alpha=0.8)
    ax.bar(x + width/2, pacd_vals, width, label="PACD Effect",
           color="#ff7f0e", alpha=0.8)

    ax.set_ylabel("Score Difference (pp)")
    ax.set_title("Prompt Effect vs PACD Effect")
    ax.set_xticks(x)
    ax.set_xticklabels(x_labels, fontsize=8)
    ax.legend()
    ax.axhline(0, color="black", linewidth=0.5)
    ax.grid(axis="y", alpha=0.3)

    for fmt in ["png", "pdf"]:
        fig.savefig(OUTPUT_DIR / f"fig3_effect_comparison.{fmt}")
    plt.close(fig)


# ── Figure 4: Failure taxonomy ───────────────────────────────────────────────

def fig4_failure_taxonomy(failure_data):
    """Stacked bar chart of failure classes."""
    if not HAS_MPL or not failure_data:
        return

    # Group by (pair, shot, dec) -> {failure_class: count}
    grouped = {}
    for row in failure_data:
        key = f"{row['model_pair']}\n{row['prompt_count']}s-{row['decoding'].split('(')[0]}"
        if key not in grouped:
            grouped[key] = {}
        grouped[key][row["failure_class"]] = int(row["count"])

    all_classes = sorted(set(c for g in grouped.values() for c in g))
    groups = sorted(grouped.keys())

    fig, ax = plt.subplots(figsize=(10, 5))
    x = np.arange(len(groups))

    bottom = np.zeros(len(groups))
    cmap = plt.cm.Set2
    for ci, cls in enumerate(all_classes):
        vals = [grouped[g].get(cls, 0) for g in groups]
        ax.bar(x, vals, 0.6, label=cls, bottom=bottom,
               color=cmap(ci / max(len(all_classes), 1)))
        bottom += vals

    ax.set_xlabel("Experiment Condition")
    ax.set_ylabel("Failure Count")
    ax.set_title("Failure Taxonomy (Raw Execution)")
    ax.set_xticks(x)
    ax.set_xticklabels(groups, fontsize=7, rotation=45, ha="right")
    ax.legend(loc="upper right", fontsize=8)
    ax.grid(axis="y", alpha=0.3)

    for fmt in ["png", "pdf"]:
        fig.savefig(OUTPUT_DIR / f"fig4_failure_taxonomy.{fmt}")
    plt.close(fig)


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Generate publication-ready figures for replication study"
    )
    parser.add_argument("--input-dir", type=str, default=None,
                        help="Directory with CSV files (default: study root)")
    args = parser.parse_args()

    input_dir = Path(args.input_dir) if args.input_dir else SCRIPT_DIR

    if not HAS_MPL:
        print("matplotlib is required for figure generation. Install with:")
        print("  pip install matplotlib")
        sys.exit(1)

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    setup_style()

    # Load CSV tables
    static = load_csv(input_dir / "static_results.csv")
    exec_res = load_csv(input_dir / "execution_results.csv")
    prompt_eff = load_csv(input_dir / "prompt_effect.csv")
    pacd_eff = load_csv(input_dir / "pacd_effect.csv")
    failure_tax = load_csv(input_dir / "failure_taxonomy.csv")

    print("Generating figures...")

    fig1_static_scores(static)
    print("  fig1_*_scores.{png,pdf}")

    fig2_execution_rates(exec_res)
    print("  fig2_execution_rates.{png,pdf}")

    fig3_effect_comparison(prompt_eff, pacd_eff)
    print("  fig3_effect_comparison.{png,pdf}")

    fig4_failure_taxonomy(failure_tax)
    print("  fig4_failure_taxonomy.{png,pdf}")

    print(f"\nAll figures saved to: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
