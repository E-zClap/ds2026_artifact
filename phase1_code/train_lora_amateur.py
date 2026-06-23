"""
LoRA Fine-Tuning for the Task-Corrupted Amateur Model.

Trains a Low-Rank Adaptation on the corrupted OpenFOAM dataset so
that the amateur model confidently predicts numerically unstable
configurations (CFL violations, solver inversions, unbounded schemes).

Usage:
    python train_lora_amateur.py \
        --dataset corrupted_dataset.jsonl \
        --output-dir ./lora_amateur_adapter \
        --base-model meta-llama/Llama-3.2-1B
"""

import argparse
import json
import os
import torch
from datasets import Dataset
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    BitsAndBytesConfig,
    TrainingArguments,
)
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training, TaskType
from trl import SFTTrainer, DataCollatorForCompletionOnlyLM


def load_jsonl(path: str):
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def format_example(example: dict, tokenizer) -> str:
    """
    Format a prompt/completion pair into the chat template expected by
    the base model. Falls back to a simple format if no chat template
    is available.
    """
    messages = [
        {"role": "user", "content": example["prompt"]},
        {"role": "assistant", "content": example["completion"]},
    ]
    try:
        return tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=False
        )
    except Exception:
        return (
            f"### Instruction:\n{example['prompt']}\n\n"
            f"### Response:\n{example['completion']}"
        )


def main():
    parser = argparse.ArgumentParser(
        description="Train LoRA adapter for the Task-Corrupted Amateur."
    )
    parser.add_argument(
        "--dataset", type=str, required=True,
        help="Path to corrupted_dataset.jsonl",
    )
    parser.add_argument(
        "--output-dir", type=str, default="./lora_amateur_adapter",
        help="Directory to save the LoRA adapter",
    )
    parser.add_argument(
        "--base-model", type=str, default="meta-llama/Llama-3.2-1B",
        help="Base model for LoRA training",
    )
    parser.add_argument("--lora-r", type=int, default=16)
    parser.add_argument("--lora-alpha", type=int, default=32)
    parser.add_argument("--lora-dropout", type=float, default=0.05)
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--grad-accum", type=int, default=2)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--max-seq-length", type=int, default=2048)
    parser.add_argument("--use-4bit", action="store_true", default=False)
    parser.add_argument(
        "--cache-dir", type=str, default="/work/7/un06797",
        help="Local directory to download/cache HuggingFace models",
    )

    args = parser.parse_args()

    # --- Model cache directory ---
    cache_dir = os.path.abspath(args.cache_dir)
    os.makedirs(cache_dir, exist_ok=True)
    print(f"Model cache directory: {cache_dir}")

    # --- Load tokenizer ---
    tokenizer = AutoTokenizer.from_pretrained(args.base_model, cache_dir=cache_dir)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
        tokenizer.pad_token_id = tokenizer.eos_token_id

    # --- Load base model ---
    compute_dtype = torch.bfloat16 if (torch.cuda.is_available() and torch.cuda.is_bf16_supported()) else torch.float16
    model_kwargs = {"device_map": "auto", "torch_dtype": compute_dtype, "cache_dir": cache_dir}
    if args.use_4bit:
        model_kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=compute_dtype,
            bnb_4bit_use_double_quant=True,
        )

    model = AutoModelForCausalLM.from_pretrained(args.base_model, **model_kwargs)
    model.config.use_cache = False

    if args.use_4bit:
        model = prepare_model_for_kbit_training(model)

    # --- Configure LoRA ---
    lora_config = LoraConfig(
        r=args.lora_r,
        lora_alpha=args.lora_alpha,
        lora_dropout=args.lora_dropout,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
        bias="none",
        task_type=TaskType.CAUSAL_LM,
    )

    model = get_peft_model(model, lora_config)
    model.print_trainable_parameters()

    # --- Load and format dataset ---
    raw_data = load_jsonl(args.dataset)
    formatted = [
        {"text": format_example(ex, tokenizer)} for ex in raw_data
    ]
    dataset = Dataset.from_list(formatted)

    # --- Detect bf16 support, fall back to fp16 ---
    use_bf16 = torch.cuda.is_available() and torch.cuda.is_bf16_supported()
    use_fp16 = not use_bf16 and torch.cuda.is_available()
    if use_bf16:
        print("Using bf16 training.")
    elif use_fp16:
        print("bf16 not supported on this GPU, falling back to fp16.")
    else:
        print("No GPU detected, training in fp32.")

    # --- Training arguments ---
    training_args = TrainingArguments(
        output_dir=args.output_dir,
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.batch_size,
        gradient_accumulation_steps=args.grad_accum,
        learning_rate=args.lr,
        weight_decay=0.01,
        warmup_ratio=0.1,
        lr_scheduler_type="cosine",
        logging_steps=5,
        save_strategy="epoch",
        bf16=use_bf16,
        fp16=use_fp16,
        report_to="none",
        remove_unused_columns=False,
    )

    # --- Completion-only data collator ---
    # The response template tells TRL where the assistant turn starts so
    # that the loss is computed only on the completion tokens.
    response_template = "### Response:\n"
    # When using a chat template, the assistant header looks different;
    # try to detect the model's pattern. Llama-style typically uses
    # "<|start_header_id|>assistant<|end_header_id|>\n\n".
    sample_text = format_example(raw_data[0], tokenizer)
    if "<|start_header_id|>assistant<|end_header_id|>" in sample_text:
        response_template = "<|start_header_id|>assistant<|end_header_id|>\n\n"

    collator = DataCollatorForCompletionOnlyLM(
        response_template=response_template,
        tokenizer=tokenizer,
    )

    # --- Train ---
    trainer = SFTTrainer(
        model=model,
        args=training_args,
        train_dataset=dataset,
        processing_class=tokenizer,
        data_collator=collator,
        max_seq_length=args.max_seq_length,
    )

    trainer.train()

    # --- Save adapter ---
    model.save_pretrained(args.output_dir)
    tokenizer.save_pretrained(args.output_dir)
    print(f"\nLoRA adapter saved to {args.output_dir}")


if __name__ == "__main__":
    main()
