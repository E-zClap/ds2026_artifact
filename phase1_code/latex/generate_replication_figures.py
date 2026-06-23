"""
Generate the two replication-study figures referenced in main.tex:
  - fig_replication_scores.pdf   (V2 physics scores, 12 conditions)
  - fig_effect_comparison.pdf    (prompt vs PACD effect)

Reads CSVs from results/same_budget_prompt_ablation/ and writes PDFs
to the same directory as this script (phase1_code/latex/).
"""
import csv
import sys
from pathlib import Path

import numpy as np

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:
    print("matplotlib required: pip install matplotlib")
    sys.exit(1)

SCRIPT_DIR = Path(__file__).resolve().parent
CSV_DIR = SCRIPT_DIR.parent.parent / "results" / "same_budget_prompt_ablation"
OUT_DIR = SCRIPT_DIR  # place alongside main.tex


def load_csv(name):
    path = CSV_DIR / name
    if not path.exists():
        print(f"WARNING: {path} not found")
        return []
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def sf(val, default=0.0):
    try:
        return float(val)
    except (ValueError, TypeError):
        return default


# ── Style ────────────────────────────────────────────────────────────────────
plt.rcParams.update({
    "font.size": 10, "font.family": "serif",
    "axes.labelsize": 11, "axes.titlesize": 12,
    "legend.fontsize": 9, "xtick.labelsize": 9, "ytick.labelsize": 9,
    "figure.dpi": 150, "savefig.dpi": 300, "savefig.bbox": "tight",
})

COLORS = {
    "llama_base":      "#1f77b4",
    "llama_pacd":      "#aec7e8",
    "qwen_coder_base": "#ff7f0e",
    "qwen_coder_pacd": "#ffbb78",
}

LABELS = {
    "llama_base":      "Llama Base",
    "llama_pacd":      "Llama PACD",
    "qwen_coder_base": "Qwen Base",
    "qwen_coder_pacd": "Qwen PACD",
}


def fig_replication_scores(rows):
    """Grouped bar: V2 physics scores across 12 conditions."""
    groups = {}
    for r in rows:
        pair = r["model_pair"]
        dec = r["decoding"].split("(")[0].strip()
        shot = int(r["prompt_count"])
        key = f"{pair}_{dec}"
        groups.setdefault(key, {})[shot] = sf(r["v2_physics_mean"])

    shots = [0, 2, 4]
    order = ["llama_base", "llama_pacd", "qwen_coder_base", "qwen_coder_pacd"]
    order = [k for k in order if k in groups]

    fig, ax = plt.subplots(figsize=(7, 4.5))
    n = len(order)
    bw = 0.7 / n
    x = np.arange(len(shots))

    for gi, gname in enumerate(order):
        vals = [groups[gname].get(s, 0) for s in shots]
        offset = (gi - n / 2 + 0.5) * bw
        bars = ax.bar(x + offset, vals, bw * 0.9,
                      label=LABELS.get(gname, gname),
                      color=COLORS.get(gname, f"C{gi}"))
        for bar, v in zip(bars, vals):
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.8,
                    f"{v:.1f}", ha="center", va="bottom", fontsize=7)

    ax.set_xlabel("Prompt Count (n-shot)")
    ax.set_ylabel("V2 Physics Score (%)")
    ax.set_xticks(x)
    ax.set_xticklabels([f"{s}-shot" for s in shots])
    ax.set_ylim(0, 105)
    ax.legend(loc="upper left", ncol=2)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()

    for fmt in ["pdf", "png"]:
        fig.savefig(OUT_DIR / f"fig_replication_scores.{fmt}")
    plt.close(fig)
    print(f"  fig_replication_scores.{{pdf,png}}")


def fig_effect_comparison(prompt_eff, pacd_eff):
    """Side-by-side bars: prompt effect (0->4 shot) vs avg PACD effect."""
    pairs = ["llama", "qwen_coder"]
    pair_labels = {"llama": "Llama", "qwen_coder": "Qwen"}

    prompt_04 = {}
    for r in prompt_eff:
        if r["decoding"] == "base" and r["metric"] == "v2_physics":
            prompt_04[r["model_pair"]] = sf(r["delta_4shot_minus_0shot"])

    pacd_avg = {}
    for pair in pairs:
        deltas = [sf(r["delta_pacd_minus_base"])
                  for r in pacd_eff
                  if r["model_pair"] == pair and r["metric"] == "v2_physics"]
        pacd_avg[pair] = np.mean(deltas) if deltas else 0

    fig, ax = plt.subplots(figsize=(5, 4))
    x = np.arange(len(pairs))
    w = 0.3

    p_vals = [prompt_04.get(p, 0) for p in pairs]
    c_vals = [pacd_avg.get(p, 0) for p in pairs]

    b1 = ax.bar(x - w / 2, p_vals, w, label="Prompt (0→4 shot)", color="#1f77b4")
    b2 = ax.bar(x + w / 2, c_vals, w, label="PACD (avg)", color="#ff7f0e")

    for bars in [b1, b2]:
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2,
                    h + (1 if h >= 0 else -3),
                    f"{h:+.1f}", ha="center", va="bottom", fontsize=8)

    ax.set_ylabel("V2 Physics Δ (pp)")
    ax.set_xticks(x)
    ax.set_xticklabels([pair_labels[p] for p in pairs])
    ax.axhline(0, color="black", linewidth=0.5)
    ax.legend()
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()

    for fmt in ["pdf", "png"]:
        fig.savefig(OUT_DIR / f"fig_effect_comparison.{fmt}")
    plt.close(fig)
    print(f"  fig_effect_comparison.{{pdf,png}}")


def main():
    static = load_csv("static_results.csv")
    prompt_eff = load_csv("prompt_effect.csv")
    pacd_eff = load_csv("pacd_effect.csv")

    print("Generating replication figures for main.tex...")
    fig_replication_scores(static)
    fig_effect_comparison(prompt_eff, pacd_eff)
    print(f"Figures saved to: {OUT_DIR}")


if __name__ == "__main__":
    main()
