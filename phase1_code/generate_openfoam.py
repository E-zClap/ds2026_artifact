"""
Main PACD Generation Pipeline.

Loads the Expert and Amateur models, builds the syntax mask, instantiates
the PhysicsAwareContrastiveProcessor, and generates OpenFOAM configuration
files from natural-language prompts.

Supports three amateur modes:
  --amateur-mode scale-decayed   (Llama-3.2-1B base)
  --amateur-mode task-corrupted  (Llama-3.2-1B + LoRA adapter)
  --amateur-mode none            (baseline: expert only, no CD)

Usage:
    python generate_openfoam.py \
        --prompt "Generate the complete system/controlDict for ..." \
        --alpha 0.5 \
        --amateur-mode scale-decayed

    python generate_openfoam.py \
        --prompt-file prompts.txt \
        --alpha-sweep 0.1 0.3 0.5 0.7 1.0 \
        --amateur-mode task-corrupted \
        --lora-adapter-path ./lora_amateur_adapter \
        --output-dir ./results
"""

import argparse
import json
import os
import time
import torch
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    BitsAndBytesConfig,
    LogitsProcessorList,
)
from peft import PeftModel

from contrastive_processor import PhysicsAwareContrastiveProcessor
from syntax_mask import build_syntax_mask_tensor


def _resolve_dtype():
    """Pick bfloat16 if supported, else float16."""
    if torch.cuda.is_available() and torch.cuda.is_bf16_supported():
        return torch.bfloat16
    return torch.float16


def load_model(model_name: str, quantize_4bit: bool = True, cache_dir: str = None):
    """Load a causal LM with optional 4-bit quantization."""
    dtype = _resolve_dtype()
    kwargs = {"device_map": "auto", "torch_dtype": dtype}
    if cache_dir:
        kwargs["cache_dir"] = cache_dir
    if quantize_4bit:
        kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=dtype,
            bnb_4bit_use_double_quant=True,
        )
    model = AutoModelForCausalLM.from_pretrained(model_name, **kwargs)
    model.eval()
    return model


def load_amateur(
    mode: str,
    amateur_model_name: str,
    lora_path: str = None,
    quantize_4bit: bool = True,
    cache_dir: str = None,
):
    """Load the amateur model based on the selected mode."""
    if mode == "none":
        return None
    base = load_model(amateur_model_name, quantize_4bit=quantize_4bit, cache_dir=cache_dir)
    if mode == "task-corrupted":
        if lora_path is None:
            raise ValueError("--lora-adapter-path is required for task-corrupted mode")
        base = PeftModel.from_pretrained(base, lora_path)
        base = base.merge_and_unload()
        base.eval()
    return base


def build_prompt(user_text: str, tokenizer, system_text: str = None) -> str:
    """Wrap user text in the model's chat template."""
    messages = []
    if system_text:
        messages.append({"role": "system", "content": system_text})
    messages.append({"role": "user", "content": user_text})
    try:
        return tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
    except Exception:
        prefix = f"### System:\n{system_text}\n\n" if system_text else ""
        return f"{prefix}### Instruction:\n{user_text}\n\n### Response:\n"


def generate_with_pacd(
    expert_model,
    amateur_model,
    tokenizer,
    prompt_text: str,
    alpha: float,
    alpha_max: float = 0.1,
    syntax_mask: torch.Tensor = None,
    max_new_tokens: int = 4096,
    temperature: float = 0.6,
    top_p: float = 0.9,
    system_text: str = None,
):
    """
    Generate text using Physics-Aware Contrastive Decoding.

    Returns (generated_text, metadata_dict).
    """
    formatted = build_prompt(prompt_text, tokenizer, system_text=system_text)
    inputs = tokenizer(formatted, return_tensors="pt").to(expert_model.device)
    input_len = inputs["input_ids"].shape[1]

    processors = LogitsProcessorList()

    if amateur_model is not None and syntax_mask is not None:
        processor = PhysicsAwareContrastiveProcessor(
            amateur_model=amateur_model,
            syntax_mask=syntax_mask,
            alpha=alpha,
            alpha_max=alpha_max,
        )
        processor.reset()
        processors.append(processor)

    t0 = time.perf_counter()
    with torch.no_grad():
        output_ids = expert_model.generate(
            **inputs,
            max_new_tokens=max_new_tokens,
            do_sample=True,
            temperature=temperature,
            top_p=top_p,
            repetition_penalty=1.1,
            logits_processor=processors,
        )
    t1 = time.perf_counter()

    generated_ids = output_ids[0, input_len:]
    generated_text = tokenizer.decode(generated_ids, skip_special_tokens=True)

    metadata = {
        "alpha": alpha,
        "alpha_max": alpha_max,
        "input_tokens": input_len,
        "output_tokens": len(generated_ids),
        "total_tokens": input_len + len(generated_ids),
        "wall_clock_seconds": round(t1 - t0, 3),
    }
    return generated_text, metadata


def main():
    parser = argparse.ArgumentParser(
        description="PACD: Physics-Aware Contrastive Decoding for OpenFOAM"
    )

    # --- Model paths ---
    parser.add_argument(
        "--expert-model", type=str,
        default="meta-llama/Llama-3.1-8B-Instruct",
    )
    parser.add_argument(
        "--amateur-model", type=str,
        default="meta-llama/Llama-3.2-1B",
    )
    parser.add_argument(
        "--amateur-mode", type=str, default="scale-decayed",
        choices=["scale-decayed", "task-corrupted", "none"],
    )
    parser.add_argument(
        "--lora-adapter-path", type=str, default=None,
        help="Path to LoRA adapter (required for task-corrupted mode)",
    )

    # --- Input ---
    parser.add_argument("--prompt", type=str, default=None, help="Single prompt")
    parser.add_argument(
        "--prompt-file", type=str, default=None,
        help="Text file with one prompt per line, or JSONL with 'prompt' field",
    )

    # --- PACD hyperparameters ---
    parser.add_argument("--alpha", type=float, default=0.5)
    parser.add_argument(
        "--alpha-sweep", type=float, nargs="+", default=None,
        help="Sweep multiple alpha values (overrides --alpha)",
    )
    parser.add_argument("--alpha-max", type=float, default=0.1)

    # --- Generation ---
    parser.add_argument("--max-new-tokens", type=int, default=4096)
    parser.add_argument("--temperature", type=float, default=0.6)
    parser.add_argument("--top-p", type=float, default=0.9)
    parser.add_argument("--no-quantize", action="store_true", default=False)

    # --- Few-shot ---
    parser.add_argument(
        "--fewshot", action="store_true", default=False,
        help="Use few-shot system prompt with OpenFOAM format examples (2-shot)",
    )
    parser.add_argument(
        "--fewshot-4shot", action="store_true", default=False,
        help="Use 4-shot system prompt (2 original + 2 solver-diverse examples)",
    )
    parser.add_argument(
        "--n-shot", type=int, default=None, choices=[0, 2, 4],
        help="Explicit shot count (overrides --fewshot/--fewshot-4shot)",
    )

    # --- Output ---
    parser.add_argument("--output-dir", type=str, default="./pacd_results")
    parser.add_argument(
        "--cache-dir", type=str, default="/work/7/un06797",
        help="Local directory to download/cache HuggingFace models",
    )

    # --- Multi-run ---
    parser.add_argument(
        "--run-id", type=int, default=0,
        help="Run index for multi-run variance estimation. "
             "0 = original naming (prompt000_alpha0.50.txt), "
             "1+ appends _run{N} (prompt000_alpha0.50_run1.txt). "
             "Each run uses seed = 42 + run_id for reproducibility.",
    )

    args = parser.parse_args()

    # --- Collect prompts ---
    prompts = []
    if args.prompt:
        prompts = [args.prompt]
    elif args.prompt_file:
        with open(args.prompt_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    prompts.append(obj["prompt"])
                except (json.JSONDecodeError, KeyError):
                    prompts.append(line)
    else:
        parser.error("Provide --prompt or --prompt-file")

    alphas = args.alpha_sweep if args.alpha_sweep else [args.alpha]
    quantize = not args.no_quantize
    run_id = args.run_id
    run_suffix = f"_run{run_id}" if run_id > 0 else ""

    # Set seed for reproducibility across runs
    if run_id > 0:
        seed = 42 + run_id
        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
        print(f"Run {run_id}: seed={seed}")

    os.makedirs(args.output_dir, exist_ok=True)

    # --- Early exit if all outputs already exist ---
    all_exist = True
    for pi in range(len(prompts)):
        for alpha in alphas:
            tag = f"prompt{pi:03d}_alpha{alpha:.2f}{run_suffix}"
            if not os.path.exists(os.path.join(args.output_dir, f"{tag}.txt")):
                all_exist = False
                break
        if not all_exist:
            break

    if all_exist:
        print(f"All {len(prompts) * len(alphas)} outputs already exist in {args.output_dir} (run{run_id}).")
        # Still write aggregated JSONL from existing files
        all_results = []
        for pi, prompt_text in enumerate(prompts):
            for alpha in alphas:
                tag = f"prompt{pi:03d}_alpha{alpha:.2f}{run_suffix}"
                out_path = os.path.join(args.output_dir, f"{tag}.txt")
                with open(out_path, "r", encoding="utf-8") as f:
                    existing_text = f.read()
                all_results.append({
                    "prompt_index": pi,
                    "prompt": prompt_text,
                    "alpha": alpha,
                    "run_id": run_id,
                    "amateur_mode": args.amateur_mode,
                    "generated_text": existing_text,
                    "skipped": True,
                })
        results_jsonl = f"results{run_suffix}.jsonl"
        results_path = os.path.join(args.output_dir, results_jsonl)
        with open(results_path, "w", encoding="utf-8") as f:
            for r in all_results:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"Rebuilt {results_path} ({len(all_results)} entries). Nothing to generate.")
        return

    # --- Load models ---
    cache_dir = os.path.abspath(args.cache_dir)
    os.makedirs(cache_dir, exist_ok=True)
    print(f"Model cache directory: {cache_dir}")

    print(f"Loading expert model: {args.expert_model}")
    tokenizer = AutoTokenizer.from_pretrained(args.expert_model, cache_dir=cache_dir)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
        tokenizer.pad_token_id = tokenizer.eos_token_id

    expert = load_model(args.expert_model, quantize_4bit=quantize, cache_dir=cache_dir)

    print(f"Loading amateur model ({args.amateur_mode}): {args.amateur_model}")
    amateur = load_amateur(
        mode=args.amateur_mode,
        amateur_model_name=args.amateur_model,
        lora_path=args.lora_adapter_path,
        quantize_4bit=quantize,
        cache_dir=cache_dir,
    )

    # --- Tokenizer identity check ---
    if amateur is not None:
        amateur_tokenizer = AutoTokenizer.from_pretrained(args.amateur_model, cache_dir=cache_dir)
        if tokenizer.vocab_size != amateur_tokenizer.vocab_size:
            print(
                f"WARNING: Expert vocab size ({tokenizer.vocab_size}) != "
                f"Amateur vocab size ({amateur_tokenizer.vocab_size}). "
                f"This is OK if the difference is just embedding-matrix "
                f"padding (common in same-family models). Verifying via "
                f"spot-check..."
            )
        # Spot-check a few tokens to catch reordered vocabs
        test_strings = ["deltaT", "GAMG", "linearUpwind", "0.005", "{"]
        for s in test_strings:
            exp_ids = tokenizer.encode(s, add_special_tokens=False)
            ama_ids = amateur_tokenizer.encode(s, add_special_tokens=False)
            if exp_ids != ama_ids:
                raise RuntimeError(
                    f"Tokenizer mismatch: '{s}' encodes to {exp_ids} (expert) "
                    f"vs {ama_ids} (amateur). Models must share the same tokenizer."
                )
        print("Tokenizer identity check passed.")
        del amateur_tokenizer

    # --- Build syntax mask ---
    vocab_size = expert.config.vocab_size
    device = next(expert.parameters()).device
    syntax_mask = build_syntax_mask_tensor(tokenizer, vocab_size, device)
    physical_count = int(syntax_mask.sum().item())
    print(f"Syntax mask: {physical_count}/{vocab_size} tokens marked as physical")

    # --- Few-shot context ---
    system_text = None
    n_shot = args.n_shot
    if n_shot is None:
        if args.fewshot_4shot:
            n_shot = 4
        elif args.fewshot:
            n_shot = 2
        else:
            n_shot = 0
    if n_shot >= 2:
        from fewshot_context_4shot import get_system_prompt as get_system_prompt_n
        system_text = get_system_prompt_n(n_shot)
        print(f"{n_shot}-shot mode enabled ({len(system_text)} chars of context)")

    # --- Generate (skip existing outputs) ---
    all_results = []
    for pi, prompt_text in enumerate(prompts):
        for alpha in alphas:
            tag = f"prompt{pi:03d}_alpha{alpha:.2f}{run_suffix}"
            out_path = os.path.join(args.output_dir, f"{tag}.txt")

            if os.path.exists(out_path):
                print(f"\n[{tag}] Already exists, skipping.")
                # Reload existing result so aggregated JSONL stays complete
                with open(out_path, "r", encoding="utf-8") as f:
                    existing_text = f.read()
                all_results.append({
                    "prompt_index": pi,
                    "prompt": prompt_text,
                    "alpha": alpha,
                    "run_id": run_id,
                    "amateur_mode": args.amateur_mode,
                    "generated_text": existing_text,
                    "skipped": True,
                })
                continue

            print(f"\n[{tag}] Generating (alpha={alpha}) ...")

            text, meta = generate_with_pacd(
                expert_model=expert,
                amateur_model=amateur,
                tokenizer=tokenizer,
                prompt_text=prompt_text,
                alpha=alpha,
                alpha_max=args.alpha_max,
                syntax_mask=syntax_mask,
                max_new_tokens=args.max_new_tokens,
                temperature=args.temperature,
                top_p=args.top_p,
                system_text=system_text,
            )

            result = {
                "prompt_index": pi,
                "prompt": prompt_text,
                "alpha": alpha,
                "run_id": run_id,
                "amateur_mode": args.amateur_mode,
                "generated_text": text,
                **meta,
            }
            all_results.append(result)

            # Save individual file
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(text)

            print(
                f"  Tokens: {meta['total_tokens']} "
                f"({meta['input_tokens']} in + {meta['output_tokens']} out) | "
                f"Time: {meta['wall_clock_seconds']}s"
            )

    # Save aggregated results
    results_jsonl = f"results{run_suffix}.jsonl"
    results_path = os.path.join(args.output_dir, results_jsonl)
    with open(results_path, "w", encoding="utf-8") as f:
        for r in all_results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"\n{'='*60}")
    print(f"Done. {len(all_results)} generations saved to {args.output_dir}")
    print(f"Aggregated results: {results_path}")


if __name__ == "__main__":
    main()
