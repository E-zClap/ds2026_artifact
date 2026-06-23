"""
Generate figures for the PACD OpenFOAM paper.
Produces 4 figures as PDF files in the latex/ directory.
"""

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

# Use a clean style
plt.rcParams.update({
    'font.size': 9,
    'font.family': 'serif',
    'axes.labelsize': 10,
    'axes.titlesize': 10,
    'xtick.labelsize': 8,
    'ytick.labelsize': 8,
    'legend.fontsize': 8,
    'figure.dpi': 300,
    'savefig.bbox': 'tight',
    'savefig.pad_inches': 0.05,
})

import os
OUT_DIR = os.path.dirname(os.path.abspath(__file__))

# ============================================================
# Figure 1: Overall scores by configuration
# ============================================================
def fig1_overall_bars():
    configs = ['ZS-Base', 'ZS+PACD\n(α=0.50)', 'FS-Base', 'FS+PACD\n(α=0.10)', 'FS-Fine\n(α=0.08)']
    v1_scores = [44.8, 60.5, 96.0, 96.1, 96.1]
    v2_struct = [44.9, 61.9, 98.1, 98.3, 98.1]
    v2_physics = [7.7, 29.9, 73.6, 74.6, 74.7]
    v2_combined = [44.0, 57.8, 92.5, 92.8, 92.8]

    x = np.arange(len(configs))
    width = 0.2

    fig, ax = plt.subplots(figsize=(6.5, 3.2))
    bars1 = ax.bar(x - 1.5*width, v1_scores, width, label='V1 Structural', color='#003F7D', edgecolor='white', linewidth=0.5)
    bars2 = ax.bar(x - 0.5*width, v2_struct, width, label='V2 Structural', color='#4682B4', edgecolor='white', linewidth=0.5)
    bars3 = ax.bar(x + 0.5*width, v2_physics, width, label='V2 Physics', color='#E67E22', edgecolor='white', linewidth=0.5)
    bars4 = ax.bar(x + 1.5*width, v2_combined, width, label='V2 Combined', color='#003366', edgecolor='white', linewidth=0.5)

    ax.set_ylabel('Score (%)')
    ax.set_xticks(x)
    ax.set_xticklabels(configs)
    ax.set_ylim(0, 115)
    ax.legend(loc='upper left', framealpha=0.9, ncol=2, fontsize=6)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.axhline(y=73.6, color='#E67E22', linestyle=':', alpha=0.4, linewidth=0.8)

    # Add value labels on bars (rotated to avoid overlap)
    for bars in [bars1, bars2, bars3, bars4]:
        for bar in bars:
            h = bar.get_height()
            if h > 8:
                ax.text(bar.get_x() + bar.get_width()/2., h + 1,
                        f'{h:.1f}', ha='center', va='bottom', fontsize=6,
                        rotation=90)

    fig.savefig(f'{OUT_DIR}/fig1_overall.pdf')
    fig.savefig(f'{OUT_DIR}/fig1_overall.png')
    plt.close(fig)
    print("Figure 1 saved.")


# ============================================================
# Figure 2: Zero-shot alpha sweep
# ============================================================
def fig2_zs_alpha_sweep():
    alphas = [0.0, 0.10, 0.30, 0.50, 0.70, 1.00]
    v1_struct = [44.8, 45.0, 56.2, 60.5, 59.1, 58.1]
    v2_physics = [7.7, 7.1, 27.0, 28.1, 29.9, 29.0]
    v2_combined = [44.0, 43.9, 54.2, 57.8, 56.5, 55.2]

    fig, ax = plt.subplots(figsize=(4.5, 3.0))
    ax.plot(alphas, v1_struct, 'o-', color='#003F7D', label='V1 Structural', markersize=5, linewidth=1.5)
    ax.plot(alphas, v2_physics, 's-', color='#E67E22', label='V2 Physics', markersize=5, linewidth=1.5)
    ax.plot(alphas, v2_combined, '^-', color='#4682B4', label='V2 Combined', markersize=5, linewidth=1.5)

    # Baseline reference at alpha=0
    ax.axvline(x=0, color='gray', linestyle=':', alpha=0.5, linewidth=0.8)
    ax.text(0.02, 62, 'baseline', fontsize=7, color='gray', style='italic')

    # Oracle reference
    ax.axhline(y=71.1, color='#003F7D', linestyle='--', alpha=0.4, linewidth=0.8)
    ax.text(0.82, 72, 'oracle (71.1%)', fontsize=7, color='#003F7D', alpha=0.7)

    ax.set_xlabel('Contrastive Strength (α)')
    ax.set_ylabel('Score (%)')
    ax.set_xlim(-0.05, 1.05)
    ax.set_ylim(0, 80)
    ax.legend(framealpha=0.9)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)

    fig.savefig(f'{OUT_DIR}/fig2_zs_alpha.pdf')
    fig.savefig(f'{OUT_DIR}/fig2_zs_alpha.png')
    plt.close(fig)
    print("Figure 2 saved.")


# ============================================================
# Figure 3: Few-shot alpha sweep
# ============================================================
def fig3_fs_alpha_sweep():
    # Coarse sweep
    alphas_coarse = [0.0, 0.10, 0.30, 0.50, 0.70, 1.00]
    struct_coarse = [98.1, 98.3, 98.2, 98.1, 97.9, 96.9]
    physics_coarse = [73.6, 74.6, 70.3, 67.5, 67.4, 68.6]
    combined_coarse = [92.5, 92.8, 91.8, 91.1, 90.9, 90.5]

    # Fine sweep
    alphas_fine = [0.02, 0.05, 0.08]
    physics_fine = [72.7, 72.2, 74.7]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(6.5, 3.0), gridspec_kw={'width_ratios': [3, 1.2]})

    # Left panel: full coarse sweep
    ax1.plot(alphas_coarse, struct_coarse, 'o-', color='#4682B4', label='V2 Structural', markersize=5, linewidth=1.5)
    ax1.plot(alphas_coarse, physics_coarse, 's-', color='#E67E22', label='V2 Physics', markersize=5, linewidth=1.5)
    ax1.plot(alphas_coarse, combined_coarse, '^-', color='#003366', label='V2 Combined', markersize=5, linewidth=1.5)

    ax1.axhline(y=73.6, color='#E67E22', linestyle=':', alpha=0.4, linewidth=0.8)
    ax1.set_xlabel('Contrastive Strength (α)')
    ax1.set_ylabel('Score (%)')
    ax1.set_xlim(-0.05, 1.05)
    ax1.set_ylim(60, 102)
    ax1.legend(framealpha=0.9, loc='lower left')
    ax1.spines['top'].set_visible(False)
    ax1.spines['right'].set_visible(False)
    ax1.set_title('Coarse Sweep', fontsize=9)

    # Right panel: fine sweep (physics only)
    ax2.plot(alphas_fine, physics_fine, 's-', color='#E67E22', markersize=6, linewidth=1.5)
    ax2.axhline(y=73.6, color='#E67E22', linestyle=':', alpha=0.4, linewidth=0.8, label='Baseline')
    ax2.set_xlabel('α (fine)')
    ax2.set_ylim(70, 76)
    ax2.set_xlim(0.0, 0.10)
    ax2.set_xticks(alphas_fine)
    ax2.spines['top'].set_visible(False)
    ax2.spines['right'].set_visible(False)
    ax2.set_title('Fine Sweep (Physics)', fontsize=9)
    ax2.legend(fontsize=7)

    # Annotate best point
    ax2.annotate('74.7%', xy=(0.08, 74.7), xytext=(0.06, 75.3),
                 fontsize=7, ha='center',
                 arrowprops=dict(arrowstyle='->', color='#E67E22', lw=0.8))

    fig.tight_layout()
    fig.savefig(f'{OUT_DIR}/fig3_fs_alpha.pdf')
    fig.savefig(f'{OUT_DIR}/fig3_fs_alpha.png')
    plt.close(fig)
    print("Figure 3 saved.")


# ============================================================
# Figure 4: Physics failure heatmap
# ============================================================
def fig4_failure_heatmap():
    labels = [
        'Missing nCorrectors',
        'Missing nOuterCorrectors',
        'Missing adjustTimeStep',
        'Wrong algorithm',
        'Missing nAlphaSubCycles',
        'Missing p_rgh',
        'Missing turb. model div',
        'Missing turb. k div',
        'Unbounded momentum',
        'App mismatch',
        'Bad deltaT (steady)',
        'Missing maxCo',
        'Missing energy div',
        'Missing alpha div',
        'Poor pressure solver',
    ]

    # Failure counts out of 46
    base =     [23, 20, 16, 14, 10, 10, 9, 8, 6, 6, 6, 6, 5, 5, 1]
    pacd_010 = [25, 20, 16, 16, 10,  5, 5, 3, 1, 6, 6, 9, 7, 2, 4]
    fine_008 = [22, 20, 16, 12, 10,  7, 5, 4, 1, 6, 6, 5, 7, 5, 5]

    data = np.array([base, pacd_010, fine_008]).T  # [checks x configs]
    configs_labels = ['FS-Base', 'PACD (α=0.10)', 'Fine (α=0.08)']

    fig, ax = plt.subplots(figsize=(4.5, 5.5))
    from matplotlib.colors import LinearSegmentedColormap
    cmap_custom = LinearSegmentedColormap.from_list('navy_orange', ['#F0F5FA', '#4682B4', '#003F7D', '#E67E22'], N=256)
    im = ax.imshow(data, cmap=cmap_custom, aspect='auto', vmin=0, vmax=25)

    ax.set_xticks(range(3))
    ax.set_xticklabels(configs_labels, fontsize=8)
    ax.set_yticks(range(len(labels)))
    ax.set_yticklabels(labels, fontsize=7.5)

    # Add text annotations
    for i in range(len(labels)):
        for j in range(3):
            val = data[i, j]
            color = 'white' if val > 15 else 'black'
            ax.text(j, i, str(int(val)), ha='center', va='center',
                    fontsize=7, color=color, fontweight='bold' if val > 0 else 'normal')

    # Add delta annotations
    for i in range(len(labels)):
        d_p = pacd_010[i] - base[i]
        d_f = fine_008[i] - base[i]

    cbar = fig.colorbar(im, ax=ax, shrink=0.8, label='Failure count (of 46)')
    ax.set_title('Physics Check Failures', fontsize=10)

    fig.tight_layout()
    fig.savefig(f'{OUT_DIR}/fig4_failures.pdf')
    fig.savefig(f'{OUT_DIR}/fig4_failures.png')
    plt.close(fig)
    print("Figure 4 saved.")


# ============================================================
# Figure 5: Evidence Funnel — Static Scores to Execution
# ============================================================
def fig5_evidence_funnel():
    """Bar chart showing progressive narrowing from static to execution."""
    layers = [
        'Static v1\n(structural)',
        'Static v2\n(physics)',
        'Tier 1\n(parser)',
        'Tier 2\n(raw exec)',
        'Tier 2\n(compat)',
        'Tier 2\n(full repair)',
    ]
    # Percentages for each experiment
    fs_base = [96.0, 73.6, 80.0, 0.0, 53.0, 93.0]
    fs_fine = [96.1, 74.7, 80.0, 0.0, 67.0, 80.0]
    zs_pacd = [60.5, 29.9, 9.0, 0.0, 0.0, 18.0]

    x = np.arange(len(layers))
    width = 0.25

    fig, ax = plt.subplots(figsize=(7.0, 3.5))
    bars1 = ax.bar(x - width, fs_base, width, label='FS-Base', color='#003F7D', edgecolor='white', linewidth=0.5)
    bars2 = ax.bar(x, fs_fine, width, label='FS-Fine (α=0.08)', color='#4682B4', edgecolor='white', linewidth=0.5)
    bars3 = ax.bar(x + width, zs_pacd, width, label='ZS+PACD (α=0.50)', color='#E67E22', edgecolor='white', linewidth=0.5)

    # Add value labels
    for bars in [bars1, bars2, bars3]:
        for bar in bars:
            h = bar.get_height()
            if h > 0:
                ax.text(bar.get_x() + bar.get_width()/2., h + 1.5,
                        f'{h:.0f}%', ha='center', va='bottom', fontsize=6.5)
            else:
                ax.text(bar.get_x() + bar.get_width()/2., 1.5,
                        '0%', ha='center', va='bottom', fontsize=6.5, color='#CC0000')

    # Dashed separator between static and execution layers
    ax.axvline(x=2.5, color='gray', linestyle='--', alpha=0.5, linewidth=0.8)

    ax.set_ylabel('Score / Pass Rate (%)')
    ax.set_xticks(x)
    ax.set_xticklabels(layers, fontsize=7.5)
    ax.set_ylim(0, 115)
    ax.legend(loc='upper center', framealpha=0.9, fontsize=7, ncol=3)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)

    fig.tight_layout()
    fig.savefig(f'{OUT_DIR}/fig5_funnel.pdf')
    fig.savefig(f'{OUT_DIR}/fig5_funnel.png')
    plt.close(fig)
    print("Figure 5 saved.")


# ============================================================
# Figure 6: Repair Cascade — Stacked Bar
# ============================================================
def fig6_repair_cascade():
    """Stacked bar showing completions at each repair tier."""
    experiments = ['ZS-Base\n(n=3)', 'ZS-PACD\n(n=11)', 'FS-Base\n(n=15)', 'FS-Fine\n(n=15)']
    no_repair = [0, 0, 0, 0]
    compat_only = [0, 0, 8, 10]  # completions AT compat level
    full_repair = [0, 2, 6, 2]   # ADDITIONAL completions from full repair (14-8=6, 12-10=2)
    still_fail = [3, 9, 1, 3]    # cases that still fail even with full repair

    x = np.arange(len(experiments))
    width = 0.5

    fig, ax = plt.subplots(figsize=(5.0, 3.5))

    b1 = ax.bar(x, compat_only, width, label='Compat-only fixes', color='#4682B4', edgecolor='white', linewidth=0.5)
    b2 = ax.bar(x, full_repair, width, bottom=compat_only, label='+ Content repair', color='#E67E22', edgecolor='white', linewidth=0.5)
    bottom_fail = [c + f for c, f in zip(compat_only, full_repair)]
    b3 = ax.bar(x, still_fail, width, bottom=bottom_fail, label='Still failing', color='#CCCCCC', edgecolor='white', linewidth=0.5)

    # Annotate completion rates
    completion_rates = ['0%', '18%', '93%', '80%']
    for i, (rate, bf) in enumerate(zip(completion_rates, bottom_fail)):
        total = bf
        if total > 0:
            ax.text(i, total + 0.3, rate, ha='center', va='bottom', fontsize=8, fontweight='bold',
                    color='#003F7D')
        else:
            ax.text(i, 0.3, rate, ha='center', va='bottom', fontsize=8, fontweight='bold',
                    color='#CC0000')

    ax.set_ylabel('Number of Cases')
    ax.set_xticks(x)
    ax.set_xticklabels(experiments)
    ax.set_ylim(0, 18)
    ax.legend(loc='upper left', framealpha=0.9, fontsize=7)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)

    fig.tight_layout()
    fig.savefig(f'{OUT_DIR}/fig6_repair.pdf')
    fig.savefig(f'{OUT_DIR}/fig6_repair.png')
    plt.close(fig)
    print("Figure 6 saved.")


# ============================================================
if __name__ == '__main__':
    fig1_overall_bars()
    fig2_zs_alpha_sweep()
    fig3_fs_alpha_sweep()
    fig4_failure_heatmap()
    fig5_evidence_funnel()
    fig6_repair_cascade()
    print("All figures generated.")
