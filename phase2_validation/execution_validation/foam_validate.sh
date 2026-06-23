#!/bin/bash
# ============================================================================
# Tier 1: OpenFOAM Dictionary Validation
# ============================================================================
# Uses OpenFOAM's own foamDictionary to parse each system/ and constant/ file.
# This is a real OpenFOAM parse test — if foamDictionary can read the file,
# it is valid OpenFOAM syntax.
#
# Prerequisites:
#   - OpenFOAM sourced (e.g. source /opt/openfoam/etc/bashrc)
#   - Case directories in execution_cases/
#
# Usage:
#   bash foam_validate.sh [--cases-dir execution_cases]
#
# Output:
#   foam_validate_results.json — per-case, per-file validation results
# ============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
CASES_DIR="${1:-${SCRIPT_DIR}/execution_cases}"
RESULTS_FILE="${SCRIPT_DIR}/foam_validate_results.json"

# Check OpenFOAM is available
if ! command -v foamDictionary &>/dev/null; then
    echo "ERROR: foamDictionary not found. Source OpenFOAM first."
    echo "  e.g.: module load openfoam/11.0"
    exit 1
fi

echo "OpenFOAM version: $(foamDictionary -help 2>&1 | head -1 || echo unknown)"
echo "Cases directory: ${CASES_DIR}"
echo ""

# Files to validate
SYSTEM_FILES="controlDict fvSchemes fvSolution"
CONSTANT_FILES="transportProperties turbulenceProperties"

# Temp file for building JSONL (one JSON record per line)
TMPJSONL=$(mktemp)
> "$TMPJSONL"

total_cases=0
total_pass=0
total_fail=0

for case_dir in "${CASES_DIR}"/*/; do
    [ -d "$case_dir" ] || continue
    case_name="$(basename "$case_dir")"
    total_cases=$((total_cases + 1))

    echo -n "  ${case_name} ... "

    all_ok=1
    file_results=""

    # Validate system/ files
    for fname in $SYSTEM_FILES; do
        fpath="${case_dir}system/${fname}"
        if [ ! -f "$fpath" ]; then
            file_results="${file_results}file_missing:system/${fname}\n"
            all_ok=0
            continue
        fi

        # foamDictionary tries to parse the file — exit code 0 = success
        err_output=$(foamDictionary "$fpath" -entry . 2>&1) && parse_ok=1 || parse_ok=0

        if [ $parse_ok -eq 1 ]; then
            file_results="${file_results}parse_ok:system/${fname}\n"
        else
            # Try a more lenient approach — just list entries
            err_output2=$(foamDictionary "$fpath" 2>&1) && parse_ok2=1 || parse_ok2=0
            if [ $parse_ok2 -eq 1 ]; then
                file_results="${file_results}parse_ok:system/${fname}\n"
            else
                safe_err=$(echo "$err_output2" | tail -5 | tr '\n' ' ' | cut -c1-300)
                file_results="${file_results}parse_fail:system/${fname}:${safe_err}\n"
                all_ok=0
            fi
        fi
    done

    # Validate constant/ files
    for fname in $CONSTANT_FILES; do
        fpath="${case_dir}constant/${fname}"
        if [ ! -f "$fpath" ]; then
            file_results="${file_results}file_missing:constant/${fname}\n"
            continue
        fi

        err_output=$(foamDictionary "$fpath" 2>&1) && parse_ok=1 || parse_ok=0
        if [ $parse_ok -eq 1 ]; then
            file_results="${file_results}parse_ok:constant/${fname}\n"
        else
            safe_err=$(echo "$err_output" | tail -5 | tr '\n' ' ' | cut -c1-300)
            file_results="${file_results}parse_fail:constant/${fname}:${safe_err}\n"
        fi
    done

    # Remove trailing comma from file_results
    file_results="${file_results%,}"

    if [ $all_ok -eq 1 ]; then
        echo "PASS"
        total_pass=$((total_pass + 1))
    else
        echo "FAIL"
        total_fail=$((total_fail + 1))
    fi

    # Detect application from controlDict
    app=""
    cd_path="${case_dir}system/controlDict"
    if [ -f "$cd_path" ]; then
        app=$(grep -oP 'application\s+\K\w+' "$cd_path" 2>/dev/null | head -1 || echo "")
    fi

    # Build JSON record using Python (safe escaping)
    python3 -c "
import json, sys
case_name = sys.argv[1]
app = sys.argv[2]
all_ok = sys.argv[3] == '1'
raw = sys.argv[4]
files = []
for line in raw.strip().split('\\n'):
    if not line: continue
    parts = line.split(':', 2)
    status = parts[0]
    fname = parts[1] if len(parts) > 1 else ''
    err = parts[2] if len(parts) > 2 else ''
    if status == 'file_missing':
        files.append({'file': fname, 'exists': False, 'foam_parse': False, 'error': 'file missing'})
    elif status == 'parse_ok':
        files.append({'file': fname, 'exists': True, 'foam_parse': True, 'error': None})
    elif status == 'parse_fail':
        files.append({'file': fname, 'exists': True, 'foam_parse': False, 'error': err[:300]})
rec = {'case': case_name, 'application': app, 'system_all_ok': all_ok, 'files': files}
print(json.dumps(rec))
" "$case_name" "$app" "$all_ok" "$(echo -e "$file_results")" >> "$TMPJSONL"

done

# Convert JSONL to JSON array
python3 -c "
import json
recs = [json.loads(line) for line in open('${TMPJSONL}') if line.strip()]
with open('${RESULTS_FILE}', 'w') as f:
    json.dump(recs, f, indent=2)
"
rm -f "$TMPJSONL"

echo ""
echo "============================================"
echo "  Tier 1: foamDictionary Validation Summary"
echo "============================================"
echo "  Total cases:  ${total_cases}"
echo "  Pass (all system/ files parse): ${total_pass}"
echo "  Fail: ${total_fail}"
echo "  Results: ${RESULTS_FILE}"
echo ""
