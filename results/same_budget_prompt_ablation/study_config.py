"""
Configuration for the Same-Budget Replication & Prompt-Ablation Study.

Defines model pairs, prompt-count conditions, alpha policies, and
output directory conventions.  Reuses the existing pipeline without
modifying core logic.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from pathlib import Path

# ── Paths ────────────────────────────────────────────────────────────────────

STUDY_ROOT = Path(__file__).resolve().parent
PHASE1_DIR = STUDY_ROOT.parent.parent / "phase1_code"
PHASE2_DIR = STUDY_ROOT.parent.parent / "phase2_validation"
PROMPTS_FILE = PHASE1_DIR / "prompts.jsonl"
SPLIT_DIR = PHASE2_DIR / "splits"
RESULTS_DIR = STUDY_ROOT / "results"

# ── Model pairs ──────────────────────────────────────────────────────────────

@dataclass
class ModelPair:
    """Defines an expert/amateur pair for the study."""
    name: str                # short identifier for dirs and tables
    expert: str              # HuggingFace model ID
    amateur: str             # HuggingFace model ID
    pacd_compatible: bool    # True if tokenizers match → can run PACD
    notes: str = ""

MODEL_PAIRS: Dict[str, ModelPair] = {
    "llama": ModelPair(
        name="llama",
        expert="meta-llama/Llama-3.1-8B-Instruct",
        amateur="meta-llama/Llama-3.2-1B",
        pacd_compatible=True,
        notes="Original paper pair (Llama 3.1 8B / 3.2 1B).",
    ),
    "qwen_coder": ModelPair(
        name="qwen_coder",
        expert="Qwen/Qwen2.5-Coder-7B-Instruct",
        amateur="Qwen/Qwen2.5-Coder-1.5B-Instruct",
        pacd_compatible=True,   # Vocab 152064 vs 151936 — handled by logit padding
        notes="Same-budget code-focused pair. Vocab diff handled in contrastive_processor.",
    ),
    "qwen_general": ModelPair(
        name="qwen_general",
        expert="Qwen/Qwen2.5-7B-Instruct",
        amateur="Qwen/Qwen2.5-1.5B-Instruct",
        pacd_compatible=True,   # Vocab size diff handled by logit padding
        notes="Optional same-budget general-purpose pair.",
    ),
}

# ── Prompt-count conditions ──────────────────────────────────────────────────

SHOT_COUNTS: List[int] = [0, 2, 4]

# ── Decoding conditions ─────────────────────────────────────────────────────

DECODING_MODES: List[str] = ["base", "pacd"]

# ── Alpha policy ─────────────────────────────────────────────────────────────
# Reuse paper's frozen alphas where possible.
# For new model families, run a tiny dev-only sweep and freeze.

# From Phase 2 config (paper's frozen values for Llama pair)
FROZEN_ALPHA_LLAMA = {
    "zs_structural": 0.50,
    "zs_physics":    0.70,
    "fs":            0.08,
}

# For Qwen pairs: start with same alphas; if tokenizer/decode compatible,
# reuse directly.  If dev scores diverge, run {0.05, 0.1, 0.3, 0.5} on dev.
ALPHA_TINY_SWEEP: List[float] = [0.05, 0.1, 0.3, 0.5]

# Default alpha to use when frozen policy is portable
DEFAULT_ALPHA_ZEROSHOT = 0.50
DEFAULT_ALPHA_FEWSHOT = 0.08

def get_alpha_for_condition(model_pair: str, shot_count: int,
                            use_frozen: bool = True) -> float:
    """Return the alpha to use for a given model pair + shot count.

    For Llama, always use frozen values.  For Qwen, start with the same
    frozen values; the runner will optionally do a tiny dev sweep.
    """
    if shot_count == 0:
        return DEFAULT_ALPHA_ZEROSHOT
    else:  # 2-shot or 4-shot
        return DEFAULT_ALPHA_FEWSHOT

# ── Generation settings (same as paper) ─────────────────────────────────────

GENERATION_KWARGS = {
    "max_new_tokens": 4096,
    "temperature": 0.6,
    "top_p": 0.9,
    "repetition_penalty": 1.1,
}

# ── Output directory convention ──────────────────────────────────────────────
# results/<model_pair>/<shot_count>shot_<decoding>[_alpha<value>]/

def get_output_dir(model_pair: str, shot_count: int, decoding: str,
                   alpha: Optional[float] = None) -> Path:
    """Build the canonical output directory for a run."""
    tag = f"{shot_count}shot_{decoding}"
    if decoding == "pacd" and alpha is not None:
        tag += f"_a{alpha:.2f}"
    return RESULTS_DIR / model_pair / tag

# ── Experiment matrix ────────────────────────────────────────────────────────

def build_experiment_matrix(pairs: Optional[List[str]] = None):
    """Return list of (model_pair_name, shot_count, decoding, alpha) tuples."""
    if pairs is None:
        pairs = list(MODEL_PAIRS.keys())

    experiments = []
    for pair_name in pairs:
        mp = MODEL_PAIRS[pair_name]
        for shot in SHOT_COUNTS:
            # Base decoding (no PACD)
            experiments.append((pair_name, shot, "base", None))
            # PACD decoding (only if compatible)
            if mp.pacd_compatible:
                alpha = get_alpha_for_condition(pair_name, shot)
                experiments.append((pair_name, shot, "pacd", alpha))

    return experiments

# ── Execution subset ──────────────────────────────────────────────────────────
# Reuse the same 15-prompt execution subset from Phase 2

EXECUTION_SUBSET_FILE = PHASE2_DIR / "execution_validation" / "execution_subset.jsonl"
