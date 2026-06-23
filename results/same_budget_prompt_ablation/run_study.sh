#!/bin/bash
# ============================================================================
# Same-Budget Replication & Prompt-Ablation Study — Generation Runner
#
# Runs the full experiment matrix:
#   Model pairs:  llama, qwen_coder, (optional) qwen_general
#   Prompt counts: 0-shot, 2-shot, 4-shot
#   Decoding:      base, pacd
#
# Reuses the existing generate_openfoam.py pipeline.
#
# Usage:
#   bash run_study.sh                          # all pairs
#   bash run_study.sh llama qwen_coder         # specific pairs
#   bash run_study.sh --dry-run                # print commands only
# ============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PHASE1_DIR="$(cd "$SCRIPT_DIR/../../phase1_code" && pwd)"
PROMPTS="$PHASE1_DIR/prompts.jsonl"
MAX_PARALLEL=3   # Conservative: 2 models loaded per PACD job
CACHE_DIR="/work/7/un06797"

DRY_RUN=false
SKIP_EXISTING=false
PACD_ONLY=false
N_RUNS=1
START_RUN=0
PAIRS=()

for arg in "$@"; do
    case "$arg" in
        --dry-run)       DRY_RUN=true ;;
        --skip-existing) SKIP_EXISTING=true ;;
        --pacd-only)     PACD_ONLY=true ;;
        --n-runs=*)      N_RUNS="${arg#*=}" ;;
        --start-run=*)   START_RUN="${arg#*=}" ;;
        *)               PAIRS+=("$arg") ;;
    esac
done

# Default: all pairs
if [ ${#PAIRS[@]} -eq 0 ]; then
    PAIRS=(llama qwen_coder)
fi

# Model lookups
declare -A EXPERT_MODELS
EXPERT_MODELS[llama]="meta-llama/Llama-3.1-8B-Instruct"
EXPERT_MODELS[qwen_coder]="Qwen/Qwen2.5-Coder-7B-Instruct"
EXPERT_MODELS[qwen_general]="Qwen/Qwen2.5-7B-Instruct"

declare -A AMATEUR_MODELS
AMATEUR_MODELS[llama]="meta-llama/Llama-3.2-1B"
AMATEUR_MODELS[qwen_coder]="Qwen/Qwen2.5-Coder-1.5B-Instruct"
AMATEUR_MODELS[qwen_general]="Qwen/Qwen2.5-1.5B-Instruct"

# Frozen alpha values (from paper)
ALPHA_ZEROSHOT=0.50
ALPHA_FEWSHOT=0.08

RESULTS_BASE="$SCRIPT_DIR/results"
LOGS_DIR="$SCRIPT_DIR/logs"
mkdir -p "$LOGS_DIR"

echo "============================================"
echo "Same-Budget Replication Study"
echo "  Pairs         : ${PAIRS[*]}"
echo "  Prompts       : $PROMPTS"
echo "  Results       : $RESULTS_BASE"
echo "  N runs        : $N_RUNS (starting from $START_RUN)"
echo "  Dry run       : $DRY_RUN"
echo "  Skip existing : $SKIP_EXISTING"
echo "  PACD only     : $PACD_ONLY"
echo "============================================"

wait_for_slot() {
    while [ "$(jobs -rp | wc -l)" -ge "$MAX_PARALLEL" ]; do
        sleep 5
    done
}

# launch_job <output_dir> <log_name> <expert> <amateur> <fewshot_args> <pacd_args>
launch_job() {
    local outdir="$1"; shift
    local logname="$1"; shift
    local expert="$1"; shift
    local amateur="$1"; shift
    local run_id="$1"; shift
    # Remaining args: fewshot + pacd flags

    local run_flag=""
    if [ "$run_id" -gt 0 ]; then
        run_flag="--run-id $run_id"
    fi

    local cmd="CUDA_VISIBLE_DEVICES=0 python $PHASE1_DIR/generate_openfoam.py \
        --expert-model $expert \
        --amateur-model $amateur \
        --prompt-file $PROMPTS \
        --output-dir $outdir \
        --cache-dir $CACHE_DIR \
        $run_flag \
        $*"

    # Skip if output directory already has results for this run
    local pattern
    if [ "$run_id" -gt 0 ]; then
        pattern="prompt*_run${run_id}.txt"
    else
        # Run 0: files without _run suffix, but don't match _run* files
        pattern="prompt*_alpha*.txt"
    fi
    if $SKIP_EXISTING && [ -d "$outdir" ] && ls "$outdir"/$pattern >/dev/null 2>&1; then
        echo "  [SKIP] $logname run$run_id (results exist in $outdir)"
        return
    fi

    if $DRY_RUN; then
        echo "  [DRY] $logname run$run_id"
        echo "        $cmd"
        return
    fi

    wait_for_slot
    echo "  Starting $logname run$run_id"
    mkdir -p "$outdir"
    eval "$cmd" > "$LOGS_DIR/${logname}_run${run_id}.log" 2>&1 &
}

# ─────────────────────────────────────────────────────────────────────────────
#  Run matrix
# ─────────────────────────────────────────────────────────────────────────────

for RUN_ID in $(seq $START_RUN $((N_RUNS - 1))); do
echo ""
echo "╔══════════════════════════════════════════╗"
echo "║  Run $RUN_ID / $((N_RUNS - 1))                              ║"
echo "╚══════════════════════════════════════════╝"

for PAIR in "${PAIRS[@]}"; do
    EXPERT="${EXPERT_MODELS[$PAIR]}"
    AMATEUR="${AMATEUR_MODELS[$PAIR]}"

    echo ""
    echo "═══ Pair: $PAIR (expert=$EXPERT) ═══"

    # --- 0-shot base ---
    if ! $PACD_ONLY; then
    launch_job "$RESULTS_BASE/$PAIR/0shot_base" \
        "${PAIR}_0shot_base" \
        "$EXPERT" "$AMATEUR" "$RUN_ID" \
        --amateur-mode none
    fi

    # --- 0-shot PACD ---
    launch_job "$RESULTS_BASE/$PAIR/0shot_pacd_a${ALPHA_ZEROSHOT}" \
        "${PAIR}_0shot_pacd" \
        "$EXPERT" "$AMATEUR" "$RUN_ID" \
        --amateur-mode scale-decayed \
        --alpha "$ALPHA_ZEROSHOT"

    # --- 2-shot base ---
    if ! $PACD_ONLY; then
    launch_job "$RESULTS_BASE/$PAIR/2shot_base" \
        "${PAIR}_2shot_base" \
        "$EXPERT" "$AMATEUR" "$RUN_ID" \
        --amateur-mode none --fewshot
    fi

    # --- 2-shot PACD ---
    launch_job "$RESULTS_BASE/$PAIR/2shot_pacd_a${ALPHA_FEWSHOT}" \
        "${PAIR}_2shot_pacd" \
        "$EXPERT" "$AMATEUR" "$RUN_ID" \
        --amateur-mode scale-decayed --fewshot \
        --alpha "$ALPHA_FEWSHOT"

    # --- 4-shot base ---
    if ! $PACD_ONLY; then
    launch_job "$RESULTS_BASE/$PAIR/4shot_base" \
        "${PAIR}_4shot_base" \
        "$EXPERT" "$AMATEUR" "$RUN_ID" \
        --amateur-mode none --fewshot-4shot
    fi

    # --- 4-shot PACD ---
    launch_job "$RESULTS_BASE/$PAIR/4shot_pacd_a${ALPHA_FEWSHOT}" \
        "${PAIR}_4shot_pacd" \
        "$EXPERT" "$AMATEUR" "$RUN_ID" \
        --amateur-mode scale-decayed --fewshot-4shot \
        --alpha "$ALPHA_FEWSHOT"

done
done  # end RUN_ID loop

if ! $DRY_RUN; then
    echo ""
    echo "  All jobs launched. Waiting..."
    wait
    echo "  All jobs complete."
fi

# ─────────────────────────────────────────────────────────────────────────────
#  Rebuild results.jsonl + evaluate
# ─────────────────────────────────────────────────────────────────────────────
if ! $DRY_RUN; then
    echo ""
    echo "[Post-processing] Rebuild results.jsonl and evaluate..."
    for PAIR in "${PAIRS[@]}"; do
        for dir in "$RESULTS_BASE/$PAIR"/*/; do
            [ -d "$dir" ] || continue

            for RUN_ID in $(seq $START_RUN $((N_RUNS - 1))); do
                if [ "$RUN_ID" -gt 0 ]; then
                    SUFFIX="_run${RUN_ID}"
                else
                    SUFFIX=""
                fi
                echo "  Rebuilding + evaluating: $dir (run $RUN_ID)"

                # Rebuild results${SUFFIX}.jsonl from .txt files
                python -c "
import os, json, re
d = '$dir'
run_id = $RUN_ID
suffix = '$SUFFIX'
entries = []
for f in sorted(os.listdir(d)):
    if suffix:
        m = re.match(r'prompt(\d+)_alpha([\d.]+)' + re.escape(suffix) + r'\.txt', f)
    else:
        m = re.match(r'prompt(\d+)_alpha([\d.]+)\.txt', f)
        if m and '_run' in f:
            continue  # skip _runN files when looking for run 0
    if not m: continue
    pi, alpha = int(m.group(1)), float(m.group(2))
    text = open(os.path.join(d, f), encoding='utf-8').read()
    is_pacd = 'pacd' in os.path.basename(d.rstrip('/'))
    entries.append({'prompt_index': pi, 'alpha': alpha,
                    'run_id': run_id,
                    'amateur_mode': 'scale-decayed' if is_pacd else 'none',
                    'generated_text': text})
jsonl_name = f'results{suffix}.jsonl'
with open(os.path.join(d, jsonl_name), 'w', encoding='utf-8') as out:
    for e in entries:
        out.write(json.dumps(e, ensure_ascii=False) + '\n')
print(f'    {len(entries)} entries -> {jsonl_name}')
"
                # V1 evaluation
                python "$PHASE1_DIR/evaluate_openfoam.py" \
                    --results-file "${dir}results${SUFFIX}.jsonl" \
                    --output "${dir}evaluation${SUFFIX}.json" 2>/dev/null || true

                # V2 evaluation
                python "$PHASE1_DIR/evaluate_openfoam_v2.py" \
                    --results-file "${dir}results${SUFFIX}.jsonl" \
                    --prompts "$PROMPTS" \
                    --output "${dir}evaluation_v2${SUFFIX}.json" 2>/dev/null || true
            done
        done
    done
fi

echo ""
echo "============================================"
echo "Study generation complete."
echo ""
echo "Next steps:"
echo "  1) python analyze_study.py   # static results + tables"
echo "  2) python generate_figures.py  # publication-ready plots"
echo "============================================"
