#!/bin/bash
# ============================================================================
# Full Reproducible Pipeline — Same-Budget Replication Study
#
# Single command to run the complete study from generation through reporting.
#
# Usage:
#   bash Makefile.sh              # full pipeline
#   bash Makefile.sh generate     # generation only
#   bash Makefile.sh evaluate     # evaluation only (after generate)
#   bash Makefile.sh analyze      # analysis + figures (after evaluate)
#   bash Makefile.sh execution    # extract + execute cases
#   bash Makefile.sh all          # everything
# ============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PHASE1_DIR="$(cd "$SCRIPT_DIR/../../phase1_code" && pwd)"
PROMPTS="$PHASE1_DIR/prompts.jsonl"

TARGET="${1:-all}"

step_generate() {
    echo "═══ STEP 1: Generation ═══"
    bash "$SCRIPT_DIR/run_study.sh"
}

step_evaluate() {
    echo "═══ STEP 2: Evaluation ═══"
    RESULTS_BASE="$SCRIPT_DIR/results"
    for pair_dir in "$RESULTS_BASE"/*/; do
        [ -d "$pair_dir" ] || continue
        for exp_dir in "$pair_dir"*/; do
            [ -d "$exp_dir" ] || continue
            echo "  Evaluating: $exp_dir"

            # Rebuild results.jsonl
            python -c "
import os, json, re
d = '$exp_dir'
entries = []
for f in sorted(os.listdir(d)):
    m = re.match(r'prompt(\d+)_alpha([\d.]+)\.txt', f)
    if not m: continue
    pi, alpha = int(m.group(1)), float(m.group(2))
    text = open(os.path.join(d, f), encoding='utf-8').read()
    is_pacd = 'pacd' in os.path.basename(d.rstrip('/'))
    entries.append({'prompt_index': pi, 'alpha': alpha,
                    'amateur_mode': 'scale-decayed' if is_pacd else 'none',
                    'generated_text': text})
with open(os.path.join(d, 'results.jsonl'), 'w', encoding='utf-8') as out:
    for e in entries:
        out.write(json.dumps(e, ensure_ascii=False) + '\n')
print(f'    {len(entries)} entries')
"
            # V1 and V2 evaluation
            python "$PHASE1_DIR/evaluate_openfoam.py" --results-dir "$exp_dir" \
                --output "${exp_dir}evaluation.json" 2>/dev/null || true
            python "$PHASE1_DIR/evaluate_openfoam_v2.py" --results-dir "$exp_dir" \
                --prompts "$PROMPTS" \
                --output "${exp_dir}evaluation_v2.json" 2>/dev/null || true
        done
    done
}

step_analyze() {
    echo "═══ STEP 3: Analysis ═══"
    cd "$SCRIPT_DIR"
    python analyze_study.py
    python analyze_execution.py || true
    echo ""
    echo "═══ STEP 4: Figures ═══"
    python generate_figures.py || echo "  (matplotlib not available, skipping)"
}

step_execution() {
    echo "═══ STEP 5: Execution Validation ═══"
    cd "$SCRIPT_DIR"
    python extract_study_cases.py
    echo ""
    echo "Execution cases extracted. To run on an OpenFOAM cluster:"
    echo "  1. Copy execution_cases/ to the cluster"
    echo "  2. Run: bash ../../phase2_validation/execution_validation/foam_run.sh"
    echo "  3. Copy results back and re-run: python analyze_execution.py"
}

case "$TARGET" in
    generate)
        step_generate
        ;;
    evaluate)
        step_evaluate
        ;;
    analyze)
        step_analyze
        ;;
    execution)
        step_execution
        ;;
    all)
        step_generate
        step_evaluate
        step_analyze
        step_execution
        ;;
    *)
        echo "Usage: bash Makefile.sh {generate|evaluate|analyze|execution|all}"
        exit 1
        ;;
esac

echo ""
echo "============================================"
echo "Done: $TARGET"
echo "============================================"
