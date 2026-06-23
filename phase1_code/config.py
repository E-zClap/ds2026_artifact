"""
Configuration for Physics-Aware Contrastive Decoding (PACD) pipeline.
All hyperparameters, model paths, and generation settings.
"""

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class ExpertModelConfig:
    """Expert model configuration."""
    model_name: str = "meta-llama/Llama-3.1-8B-Instruct"
    load_in_4bit: bool = True
    load_in_8bit: bool = False
    torch_dtype: str = "auto"  # auto-selects bf16 or fp16 based on hardware
    device_map: str = "auto"
    max_context_length: int = 128_000


@dataclass
class AmateurModelConfig:
    """Amateur model configuration (scale-decayed baseline)."""
    model_name: str = "meta-llama/Llama-3.2-1B"
    load_in_4bit: bool = True
    load_in_8bit: bool = False
    torch_dtype: str = "auto"  # auto-selects bf16 or fp16 based on hardware
    device_map: str = "auto"


@dataclass
class LoRAConfig:
    """Low-Rank Adaptation configuration for task-corrupted amateur."""
    base_model_name: str = "meta-llama/Llama-3.2-1B"
    r: int = 16
    lora_alpha: int = 32
    lora_dropout: float = 0.05
    target_modules: List[str] = field(
        default_factory=lambda: ["q_proj", "k_proj", "v_proj", "o_proj"]
    )
    bias: str = "none"
    task_type: str = "CAUSAL_LM"


@dataclass
class LoRATrainingConfig:
    """Training hyperparameters for LoRA fine-tuning."""
    output_dir: str = "./lora_amateur_adapter"
    num_train_epochs: int = 3
    per_device_train_batch_size: int = 4
    gradient_accumulation_steps: int = 2
    learning_rate: float = 2e-4
    weight_decay: float = 0.01
    warmup_ratio: float = 0.1
    lr_scheduler_type: str = "cosine"
    logging_steps: int = 5
    save_strategy: str = "epoch"
    max_seq_length: int = 2048
    fp16: bool = False
    bf16: bool = True


@dataclass
class PACDConfig:
    """Physics-Aware Contrastive Decoding hyperparameters."""
    # Contrastive penalty strength
    alpha: float = 0.5
    # Adaptive Plausibility Constraint truncation threshold
    alpha_max: float = 0.1
    # Alpha values to sweep during evaluation
    alpha_sweep: List[float] = field(default_factory=lambda: [0.1, 0.3, 0.5, 0.7, 1.0])


@dataclass
class GenerationConfig:
    """Generation hyperparameters for OpenFOAM config synthesis."""
    max_new_tokens: int = 4096
    do_sample: bool = True
    temperature: float = 0.6
    top_p: float = 0.9
    repetition_penalty: float = 1.1


@dataclass
class DatasetConfig:
    """Corrupted dataset generation settings."""
    output_path: str = "./corrupted_dataset.jsonl"
    num_cfl_violations: int = 30
    num_solver_inversions: int = 30
    num_unbounded_schemes: int = 30
    seed: int = 42
