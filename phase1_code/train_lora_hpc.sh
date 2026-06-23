#!/bin/bash
# ============================================================================
# HPC Job Script — LoRA Fine-Tuning for Task-Corrupted Amateur
#
# Scheduler directives are provided for both SLURM and PBS.
# Uncomment the block that matches your HPC scheduler.
# ============================================================================

# ── SLURM ──────────────────────────────────────────────────────────────────
#SBATCH --job-name=lora_amateur
#SBATCH --time=04:00:00
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --gpus-per-node=1
#SBATCH --mem=48G
#SBATCH --output=lora_train_%j.log

# ── PBS (uncomment if using PBS, comment out SLURM above) ──────────────────
##PBS -N lora_amateur
##PBS -l walltime=04:00:00
##PBS -l select=1:ncpus=8:mem=48gb:ngpus=1
##PBS -j oe

set -euo pipefail

# ── EDIT THESE PATHS ───────────────────────────────────────────────────────
# Set to your HPC scratch / fast-storage directory for model weights
CACHE_DIR="/work/7/un06797/hf_cache"
export HF_HOME="$CACHE_DIR"
export TRANSFORMERS_CACHE="$CACHE_DIR/hub"
export HF_DATASETS_CACHE="$CACHE_DIR/datasets"
mkdir -p "$CACHE_DIR"
# Set to wherever you cloned the project
PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"

# Base model to train LoRA on (the amateur / smaller model)
BASE_MODEL="meta-llama/Llama-3.2-1B"

# Output directories
CORRUPTED_DATASET="$PROJECT_DIR/corrupted_dataset.jsonl"
LORA_OUTPUT="$PROJECT_DIR/lora_amateur_adapter"

# ── Load modules (adjust to your HPC) ─────────────────────────────────────
module load python 2>/dev/null || true
module load cuda 2>/dev/null || true

# ── Install dependencies (pip install --user, only first run) ──────────────
export PYTHONUSERBASE="/work/7/un06797/pip_packages"
export PATH="$PYTHONUSERBASE/bin:$PATH"
mkdir -p "$PYTHONUSERBASE"
pip install --quiet --upgrade --user pip
pip install --quiet --user -r "$PROJECT_DIR/requirements.txt"

echo "============================================"
echo "  LoRA Training — Task-Corrupted Amateur"
echo "============================================"
echo "  Base model : $BASE_MODEL"
echo "  Cache dir  : $CACHE_DIR"
echo "  GPU        : $(nvidia-smi --query-gpu=name --format=csv,noheader 2>/dev/null || echo 'N/A')"
echo ""

# ── STEP 1: Generate corrupted dataset ─────────────────────────────────────
if [ ! -f "$CORRUPTED_DATASET" ]; then
    echo ">>> Generating corrupted dataset ..."
    python "$PROJECT_DIR/generate_corrupted_dataset.py" \
        --output "$CORRUPTED_DATASET" \
        --num-cfl 35 --num-solver 35 --num-scheme 30
    echo "    Saved: $CORRUPTED_DATASET"
else
    echo ">>> Corrupted dataset already exists: $CORRUPTED_DATASET"
fi

echo ""

# ── STEP 2: Train LoRA adapter ────────────────────────────────────────────
echo ">>> Starting LoRA training ..."
python "$PROJECT_DIR/train_lora_amateur.py" \
    --dataset "$CORRUPTED_DATASET" \
    --output-dir "$LORA_OUTPUT" \
    --base-model "$BASE_MODEL" \
    --cache-dir "$CACHE_DIR" \
    --lora-r 16 \
    --lora-alpha 32 \
    --lora-dropout 0.05 \
    --epochs 3 \
    --batch-size 4 \
    --grad-accum 2 \
    --lr 2e-4 \
    --max-seq-length 2048 \
    --use-4bit

echo ""
echo "============================================"
echo "  Training complete."
echo "  LoRA adapter saved to: $LORA_OUTPUT"
echo "============================================"
echo ""
echo "To use the adapter for PACD generation:"
echo "  python generate_openfoam.py \\"
echo "    --expert-model meta-llama/Llama-3.1-8B-Instruct \\"
echo "    --amateur-model $BASE_MODEL \\"
echo "    --lora-adapter $LORA_OUTPUT \\"
echo "    --amateur-mode task-corrupted \\"
echo "    --alpha 0.5 \\"
echo "    --prompt-file prompts.jsonl \\"
echo "    --cache-dir $CACHE_DIR"
