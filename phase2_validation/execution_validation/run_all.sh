#!/bin/bash
# ============================================================================
# Master script: run all execution validation tiers
# ============================================================================
# Usage on your supercomputer:
#   1. Copy the entire execution_validation/ folder
#   2. Source OpenFOAM:  source /opt/openfoam2312/etc/bashrc
#   3. Run:  bash run_all.sh
# ============================================================================

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

# Accept optional cases directory (default: local execution_cases/)
CASES_DIR="${1:-${SCRIPT_DIR}/execution_cases}"

echo "============================================"
echo "  PACD Execution Validation Pipeline"
echo "============================================"
echo "  Cases directory: ${CASES_DIR}"
echo ""

# Tier 1: foamDictionary parse validation (all cases)
echo ">>> Tier 1: foamDictionary validation..."
bash foam_validate.sh "$CASES_DIR"
echo ""

# Tier 2A: Raw execution (no sanitizer/repair — tests raw LLM output quality)
echo ">>> Tier 2A: Raw solver execution (no repair)..."
bash foam_run.sh --cases-dir "$CASES_DIR" --timeout 120 --mode raw
echo ""

# Tier 2B: Compat-only execution (OF11 schema fixes only — wallDist, PIMPLE, etc.)
echo ">>> Tier 2B: Compat-only solver execution (schema fixes only)..."
bash foam_run.sh --cases-dir "$CASES_DIR" --timeout 120 --mode compat
echo ""

# Tier 2C: Repair-harness execution (full sanitizer + fixers)
echo ">>> Tier 2C: Repair-harness solver execution..."
bash foam_run.sh --cases-dir "$CASES_DIR" --timeout 120 --mode repair
echo ""

# Analysis (auto-detects all available results files)
echo ">>> Analyzing results..."
python3 analyze_foam_results.py
echo ""
echo "Done. Check foam_validate_results.json, foam_run_results_raw.json, foam_run_results_compat.json, and foam_run_results.json"
