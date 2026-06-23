#!/bin/bash
# ============================================================================
# PACD Benchmark Runner  (v3 — per-alpha parallelism, baseline bug fixed)
#
# Fixes vs v2:
#   - Baselines always run (no results.jsonl skip) — Python per-file skip
#     handles existing .txt files, so new prompts always get baselines.
#   - MAX_PARALLEL=6: each process ~7 GB (expert 5 GB + amateur 1 GB + overhead).
#     6 × 7 GB = 42 GB, fits in 47 GB MIG slice.
#
# Jobs: 2 baselines + 5 fewshot-PACD alphas + 5 zeroshot-PACD alphas
#       + 3 fine-alpha = 15 total, 6 at a time.
#
# Usage:
#   bash run_benchmark.sh                # default models
#   bash run_benchmark.sh meta-llama/Llama-3.1-8B-Instruct
# ============================================================================
set -euo pipefail

EXPERT="${1:-meta-llama/Llama-3.1-8B-Instruct}"
AMATEUR="meta-llama/Llama-3.2-1B"
PROMPTS="prompts.jsonl"
MAX_PARALLEL=6   # 6 × ~7 GB = 42 GB; fits in 47 GB MIG slice

echo "============================================"
echo "PACD Benchmark v3  (per-alpha parallelism)"
echo "  Expert      : $EXPERT"
echo "  Amateur     : $AMATEUR"
echo "  Prompts     : $PROMPTS"
echo "  Max parallel: $MAX_PARALLEL"
echo "============================================"

wait_for_slot() {
    while [ "$(jobs -rp | wc -l)" -ge "$MAX_PARALLEL" ]; do
        sleep 5
    done
}

# launch_job <output_dir> <log_name> <extra_args...>
launch_job() {
    local outdir="$1"; shift
    local logname="$1"; shift
    wait_for_slot
    echo "  Starting $logname"
    mkdir -p "$outdir"
    CUDA_VISIBLE_DEVICES=0 python generate_openfoam.py \
        --expert-model "$EXPERT" \
        --amateur-model "$AMATEUR" \
        --prompt-file "$PROMPTS" \
        "$@" \
        --output-dir "$outdir" \
        > "logs/$logname.log" 2>&1 &
}

mkdir -p logs

# ─────────────────────────────────────────────────────────────────────────
#  Baselines (no amateur, ~4 GB each)
#  Always run — Python per-file skip means only missing prompts generated.
# ─────────────────────────────────────────────────────────────────────────
echo ""
echo "[Baselines]"

launch_job ./results/fewshot_baseline "fewshot_baseline" \
    --amateur-mode none --fewshot

launch_job ./results/zeroshot_baseline "zeroshot_baseline" \
    --amateur-mode none

# ─────────────────────────────────────────────────────────────────────────
#  Few-shot + PACD — one job per alpha
# ─────────────────────────────────────────────────────────────────────────
echo ""
echo "[Few-shot + PACD]"

for alpha in 0.1 0.3 0.5 0.7 1.0; do
    launch_job ./results/fewshot_pacd "fewshot_pacd_a${alpha}" \
        --amateur-mode scale-decayed --fewshot --alpha-sweep "$alpha"
done

# ─────────────────────────────────────────────────────────────────────────
#  Zero-shot + PACD — one job per alpha
# ─────────────────────────────────────────────────────────────────────────
echo ""
echo "[Zero-shot + PACD]"

for alpha in 0.1 0.3 0.5 0.7 1.0; do
    launch_job ./results/zeroshot_pacd "zeroshot_pacd_a${alpha}" \
        --amateur-mode scale-decayed --alpha-sweep "$alpha"
done

# ─────────────────────────────────────────────────────────────────────────
#  Fine alpha sweep (few-shot) — one job per alpha
# ─────────────────────────────────────────────────────────────────────────
echo ""
echo "[Fine alpha sweep]"

for alpha in 0.02 0.05 0.08; do
    launch_job ./results/fewshot_pacd_fine "fewshot_fine_a${alpha}" \
        --amateur-mode scale-decayed --fewshot --alpha-sweep "$alpha"
done

# ─────────────────────────────────────────────────────────────────────────
echo ""
echo "  All jobs launched. Waiting for completion..."
wait
echo "  All jobs done."

# ─────────────────────────────────────────────────────────────────────────
#  Rebuild results.jsonl for all dirs (reads .txt files directly)
# ─────────────────────────────────────────────────────────────────────────
echo ""
echo "[Rebuild] Merging outputs into results.jsonl..."
for dir in fewshot_baseline zeroshot_baseline fewshot_pacd zeroshot_pacd fewshot_pacd_fine; do
    echo "  Rebuilding ./results/$dir/results.jsonl"
    python -c "
import os, json, re, sys
d = './results/$dir'
entries = []
for f in sorted(os.listdir(d)):
    m = re.match(r'prompt(\d+)_alpha([\d.]+)\.txt', f)
    if not m: continue
    pi, alpha = int(m.group(1)), float(m.group(2))
    text = open(os.path.join(d, f), encoding='utf-8').read()
    entries.append({'prompt_index': pi, 'alpha': alpha,
                    'amateur_mode': 'scale-decayed' if '$dir' != 'fewshot_baseline' and '$dir' != 'zeroshot_baseline' else 'none',
                    'generated_text': text})
with open(os.path.join(d, 'results.jsonl'), 'w', encoding='utf-8') as out:
    for e in entries:
        out.write(json.dumps(e, ensure_ascii=False) + '\n')
print(f'    {len(entries)} entries from {d}')
"
done

# ─────────────────────────────────────────────────────────────────────────
#  Evaluate all results (fast, CPU-only)
# ─────────────────────────────────────────────────────────────────────────
echo ""
echo "[Evaluation]"
for dir in fewshot_baseline zeroshot_baseline fewshot_pacd zeroshot_pacd fewshot_pacd_fine; do
    echo "  Evaluating $dir ..."
    python evaluate_openfoam.py --results-dir ./results/$dir
done

# ─── Summary ────────────────────────────────────────────────────────────
echo ""
echo "============================================"
echo "All experiments complete."
echo ""
echo "Results:"
echo "  ./results/fewshot_baseline/   (few-shot, no CD)"
echo "  ./results/zeroshot_baseline/  (zero-shot, no CD)"
echo "  ./results/fewshot_pacd/       (few-shot + PACD, a in {0.1,0.3,0.5,0.7,1.0})"
echo "  ./results/zeroshot_pacd/      (zero-shot + PACD, a in {0.1,0.3,0.5,0.7,1.0})"
echo "  ./results/fewshot_pacd_fine/  (few-shot + PACD, a in {0.02,0.05,0.08})"
echo ""
echo "Logs: ./logs/"
echo ""
echo "Evaluations:"
for dir in fewshot_baseline zeroshot_baseline fewshot_pacd zeroshot_pacd fewshot_pacd_fine; do
    echo "  ./results/$dir/evaluation.json"
done
echo "============================================"
