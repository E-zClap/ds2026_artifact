"""
Phase 2 validation configuration.
Shared paths, frozen alpha settings, and solver-family groupings.
"""

import os
from pathlib import Path

# ── Paths ────────────────────────────────────────────────────────────────────

PHASE1_DIR = Path(__file__).resolve().parent.parent / "phase1_code"
RESULTS_DIR = PHASE1_DIR / "results"
PROMPTS_FILE = PHASE1_DIR / "prompts.jsonl"

PHASE2_DIR = Path(__file__).resolve().parent
SPLIT_DIR = PHASE2_DIR / "splits"

# ── Frozen alpha configurations ──────────────────────────────────────────────

FROZEN_ALPHA = {
    "zs_pacd_structural": 0.50,
    "zs_pacd_physics":    0.70,
    "fs_pacd":            0.08,
}

# ── Experiment directories ───────────────────────────────────────────────────

EXPERIMENTS = {
    "zs_base":  RESULTS_DIR / "zeroshot_baseline",
    "zs_pacd":  RESULTS_DIR / "zeroshot_pacd",
    "fs_base":  RESULTS_DIR / "fewshot_baseline",
    "fs_pacd":  RESULTS_DIR / "fewshot_pacd",
    "fs_fine":  RESULTS_DIR / "fewshot_pacd_fine",
}

# ── Solver family groupings ─────────────────────────────────────────────────
# Based on Phase 1 physics results:
#   PACD helps buoyancy/compressible, hurts density-based/acoustic

SOLVER_FAMILIES = {
    "common": [
        "simpleFoam", "pimpleFoam", "icoFoam", "pisoFoam",
    ],
    "buoyancy_compressible": [
        "buoyantPimpleFoam", "buoyantBoussinesqSimpleFoam",
        "rhoSimpleFoam", "rhoPimpleFoam",
    ],
    "density_exotic": [
        "rhoCentralFoam", "sonicFoam",
        "compressibleInterFoam", "interPhaseChangeFoam",
    ],
    "multiphase": [
        "interFoam",
    ],
}

# Reverse lookup: solver → family
SOLVER_TO_FAMILY = {}
for family, solvers in SOLVER_FAMILIES.items():
    for s in solvers:
        SOLVER_TO_FAMILY[s] = family

# ── Random seed for reproducibility ─────────────────────────────────────────

SPLIT_SEED = 42
