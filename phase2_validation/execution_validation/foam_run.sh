#!/bin/bash
# ============================================================================
# Tier 2: Real OpenFOAM Solver Execution
# ============================================================================
# For each parse-OK case, creates a minimal box mesh and attempts to run
# the solver for a few time steps. Tests whether OpenFOAM can actually
# initialize and step the solver with the generated configuration.
#
# The approach:
#   1. Generate a minimal blockMeshDict (unit cube, coarse mesh)
#   2. Create minimal 0/ boundary condition files (uniform fields)
#   3. Override controlDict endTime to run only a few steps
#   4. Run blockMesh → solver → check exit code
#
# This tests: solver initialization, scheme/solver compatibility,
# field name consistency, and basic numerical stability.
# It does NOT test physics accuracy (the mesh is too coarse).
#
# Prerequisites:
#   - OpenFOAM sourced
#   - foam_validate.sh already run (uses its results to pick cases)
#   - Or pass --all to try all cases
#
# Usage:
#   bash foam_run.sh [--all] [--max-cases 12] [--timeout 60]
#
# Output:
#   foam_run_results.json — per-case execution results
# ============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
CASES_DIR="${SCRIPT_DIR}/execution_cases"
VALIDATE_RESULTS="${SCRIPT_DIR}/foam_validate_results.json"

MAX_CASES=999  # process all by default (no artificial limit)
TIMEOUT=300    # seconds per solver run (extended for convergence testing)
RUN_ALL=0
MODE="repair"  # "raw" = minimal env setup only; "repair" = full harness

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --all) RUN_ALL=1; shift ;;
        --max-cases) MAX_CASES="$2"; shift 2 ;;
        --timeout) TIMEOUT="$2"; shift 2 ;;
        --cases-dir) CASES_DIR="$2"; shift 2 ;;
        --mode) MODE="$2"; shift 2 ;;
        *) echo "Unknown arg: $1"; exit 1 ;;
    esac
done

# Validate mode
case "$MODE" in
    raw|compat|repair) ;;
    *) echo "ERROR: --mode must be 'raw', 'compat', or 'repair' (got '$MODE')"; exit 1 ;;
esac

# Set results file based on mode
case "$MODE" in
    raw)    RESULTS_FILE="${SCRIPT_DIR}/foam_run_results_raw.json" ;;
    compat) RESULTS_FILE="${SCRIPT_DIR}/foam_run_results_compat.json" ;;
    repair) RESULTS_FILE="${SCRIPT_DIR}/foam_run_results.json" ;;
esac

# Check OpenFOAM is available
for cmd in blockMesh foamDictionary; do
    if ! command -v "$cmd" &>/dev/null; then
        echo "ERROR: $cmd not found. Source OpenFOAM first."
        exit 1
    fi
done

# Detect OpenFOAM version: Foundation (11+) uses foamRun, ESI uses solver binaries
USE_FOAMRUN=0
if command -v foamRun &>/dev/null; then
    USE_FOAMRUN=1
    echo "Detected OpenFOAM Foundation (foamRun available)"
else
    echo "Detected OpenFOAM ESI (individual solver binaries)"
fi

echo "============================================"
echo "  Tier 2: Real OpenFOAM Solver Execution"
echo "============================================"
echo "  Mode:     ${MODE} $(case $MODE in raw) echo '(no sanitizer/repair)';; compat) echo '(OF11 schema fixes only)';; repair) echo '(full repair harness)';; esac)"
echo "  Timeout per case: ${TIMEOUT}s"
echo "  Max cases: ${MAX_CASES}"
echo "  Solver dispatch: $([ $USE_FOAMRUN -eq 1 ] && echo 'foamRun' || echo 'direct')"
echo "  Results:  ${RESULTS_FILE}"
echo ""

# ---------------------------------------------------------------------------
# Helper: normalize solver application names (fix case-sensitivity)
# OpenFOAM Foundation 11's foamRun is case-sensitive.
# LLM outputs often have wrong case: interFoAM, buoyantPimpleFOAM, etc.
# ---------------------------------------------------------------------------
normalize_app() {
    local raw="$1"
    case "$raw" in
        # Exact matches (already correct)
        simpleFoam|pimpleFoam|pisoFoam|icoFoam) echo "$raw" ;;
        interFoam|interPhaseChangeFoam|compressibleInterFoam) echo "$raw" ;;
        buoyantSimpleFoam|buoyantPimpleFoam|buoyantBoussinesqSimpleFoam|buoyantBoussinesqPimpleFoam) echo "$raw" ;;
        rhoSimpleFoam|rhoPimpleFoam|rhoCentralFoam) echo "$raw" ;;
        sonicFoam|laplacianFoam|potentialFoam|scalarTransportFoam) echo "$raw" ;;
        # Case-insensitive corrections
        [iI][nN][tT][eE][rR][fF][oO][aA][mM]) echo "interFoam" ;;
        [sS][iI][mM][pP][lL][eE][fF][oO][aA][mM]) echo "simpleFoam" ;;
        [pP][iI][mM][pP][lL][eE][fF][oO][aA][mM]) echo "pimpleFoam" ;;
        [pP][iI][sS][oO][fF][oO][aA][mM]) echo "pisoFoam" ;;
        [iI][cC][oO][fF][oO][aA][mM]) echo "icoFoam" ;;
        [iI][nN][tT][eE][rR][pP][hH][aA][sS][eE][cC][hH][aA][nN][gG][eE][fF][oO][aA][mM]) echo "interPhaseChangeFoam" ;;
        *[cC]ompressible[iI]nter[fF][oO][aA][mM]) echo "compressibleInterFoam" ;;
        *[bB]uoyant[bB]oussinesq[sS]imple[fF][oO][aA][mM]) echo "buoyantBoussinesqSimpleFoam" ;;
        *[bB]uoyant[bB]oussinesq[pP]imple[fF][oO][aA][mM]) echo "buoyantBoussinesqPimpleFoam" ;;
        *[bB]uoyant[sS]imple[fF][oO][aA][mM]) echo "buoyantSimpleFoam" ;;
        *[bB]uoyant[pP]imple[fF][oO][aA][mM]) echo "buoyantPimpleFoam" ;;
        *[rR]ho[sS]imple[fF][oO][aA][mM]) echo "rhoSimpleFoam" ;;
        *[rR]ho[pP]imple[fF][oO][aA][mM]) echo "rhoPimpleFoam" ;;
        *[rR]ho[cC]entral[fF][oO][aA][mM]) echo "rhoCentralFoam" ;;
        *[sS]onic[fF][oO][aA][mM]) echo "sonicFoam" ;;
        # Fallback: return as-is
        *) echo "$raw" ;;
    esac
}

# ---------------------------------------------------------------------------
# Helper: create minimal blockMeshDict for a unit-cube mesh
# ---------------------------------------------------------------------------
create_blockmesh() {
    local case_dir="$1"
    cat > "${case_dir}/system/blockMeshDict" <<'BMDEOF'
FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    object      blockMeshDict;
}

convertToMeters 1;

vertices
(
    (0 0 0)
    (1 0 0)
    (1 1 0)
    (0 1 0)
    (0 0 1)
    (1 0 1)
    (1 1 1)
    (0 1 1)
);

blocks
(
    hex (0 1 2 3 4 5 6 7) (10 10 10) simpleGrading (1 1 1)
);

edges
(
);

boundary
(
    inlet
    {
        type patch;
        faces
        (
            (0 4 7 3)
        );
    }
    outlet
    {
        type patch;
        faces
        (
            (1 2 6 5)
        );
    }
    walls
    {
        type wall;
        faces
        (
            (0 1 5 4)
            (2 3 7 6)
            (0 3 2 1)
            (4 5 6 7)
        );
    }
);

mergePatchPairs
(
);
BMDEOF
}

# ---------------------------------------------------------------------------
# Helper: detect solver family and create appropriate 0/ BC files
# ---------------------------------------------------------------------------
create_boundary_conditions() {
    local case_dir="$1"
    local app="$2"

    local zero_dir="${case_dir}/0"
    mkdir -p "$zero_dir"

    # Remove the README placeholder if present
    rm -f "${zero_dir}/README"

    # Determine which fields are needed based on solver
    local fields_incompressible="p U"
    local fields_turbulence="k epsilon omega nut"
    local fields_temperature="T"
    local fields_phase="alpha.water"
    local fields_compressible="p rho"

    local make_fields="$fields_incompressible $fields_turbulence"

    case "$app" in
        simple[Ff]oam|pimple[Ff]oam|piso[Ff]oam|ico[Ff]oam)
            make_fields="$fields_incompressible $fields_turbulence"
            ;;
        buoyant[Bb]oussinesq*)
            make_fields="$fields_incompressible $fields_turbulence $fields_temperature p_rgh"
            ;;
        buoyant[Pp]imple[Ff]oam|buoyant[Ss]imple[Ff]oam)
            make_fields="p p_rgh U $fields_turbulence $fields_temperature alphat"
            ;;
        rho[Ss]imple[Ff]oam|rho[Pp]imple[Ff]oam|rho[Cc]entral[Ff]oam|sonic[Ff]oam)
            make_fields="$fields_compressible U $fields_turbulence $fields_temperature alphat"
            ;;
        compressibleInter[Ff]oam)
            make_fields="$fields_incompressible $fields_turbulence $fields_phase $fields_temperature alphat p_rgh"
            ;;
        inter[Ff]oam|interPhaseChange[Ff]oam|multiphase*)
            make_fields="$fields_incompressible $fields_turbulence $fields_phase p_rgh"
            ;;
        *)
            # Fallback: basic incompressible fields
            make_fields="$fields_incompressible $fields_turbulence"
            ;;
    esac

    for field in $make_fields; do
        # Skip if file already exists (model might have generated it)
        [ -f "${zero_dir}/${field}" ] && continue

        local field_class="volScalarField"
        local dimensions="[0 0 0 0 0 0 0]"
        local internal_value="uniform 0"
        local inlet_type="fixedValue"
        local inlet_value="uniform 0"
        local outlet_type="zeroGradient"
        local outlet_value=""
        local walls_type="zeroGradient"
        local walls_value=""

        # Determine if this is a compressible solver (absolute pressure)
        local is_compressible=0
        case "$app" in
            rho*|buoyantPimpleFoam|buoyantSimpleFoam|sonicFoam|compressibleInterFoam)
                is_compressible=1 ;;
        esac

        case "$field" in
            U)
                field_class="volVectorField"
                dimensions="[0 1 -1 0 0 0 0]"
                internal_value="uniform (0.01 0 0)"
                inlet_value="uniform (0.01 0 0)"
                walls_type="noSlip"
                ;;
            p)
                if [ $is_compressible -eq 1 ]; then
                    # Absolute pressure for compressible solvers
                    dimensions="[1 -1 -2 0 0 0 0]"
                    internal_value="uniform 1e5"
                    inlet_type="zeroGradient"
                    outlet_type="fixedValue"
                    outlet_value="uniform 1e5"
                else
                    # Kinematic pressure for incompressible solvers
                    dimensions="[0 2 -2 0 0 0 0]"
                    internal_value="uniform 0"
                    inlet_type="zeroGradient"
                    outlet_type="fixedValue"
                    outlet_value="uniform 0"
                fi
                ;;
            p_rgh)
                dimensions="[1 -1 -2 0 0 0 0]"
                internal_value="uniform 1e5"
                inlet_type="fixedValue"
                inlet_value="uniform 1e5"
                outlet_type="fixedValue"
                outlet_value="uniform 1e5"
                ;;
            rho)
                dimensions="[1 -3 0 0 0 0 0]"
                internal_value="uniform 1"
                inlet_type="fixedValue"
                inlet_value="uniform 1"
                ;;
            k)
                dimensions="[0 2 -2 0 0 0 0]"
                internal_value="uniform 0.1"
                inlet_type="fixedValue"
                inlet_value="uniform 0.1"
                ;;
            epsilon)
                dimensions="[0 2 -3 0 0 0 0]"
                internal_value="uniform 0.01"
                inlet_type="fixedValue"
                inlet_value="uniform 0.01"
                ;;
            omega)
                dimensions="[0 0 -1 0 0 0 0]"
                internal_value="uniform 1"
                inlet_type="fixedValue"
                inlet_value="uniform 1"
                ;;
            nut)
                dimensions="[0 2 -1 0 0 0 0]"
                inlet_type="calculated"
                inlet_value="uniform 0"
                outlet_type="calculated"
                outlet_value="uniform 0"
                walls_type="nutkWallFunction"
                walls_value="uniform 0"
                ;;
            T)
                dimensions="[0 0 0 1 0 0 0]"
                internal_value="uniform 300"
                inlet_type="fixedValue"
                inlet_value="uniform 300"
                ;;
            alpha.water)
                dimensions="[0 0 0 0 0 0 0]"
                internal_value="uniform 0"
                inlet_type="fixedValue"
                inlet_value="uniform 0"
                ;;
            alphat)
                dimensions="[1 -1 -1 0 0 0 0]"
                internal_value="uniform 0"
                inlet_type="calculated"
                inlet_value="uniform 0"
                outlet_type="calculated"
                outlet_value="uniform 0"
                walls_type="compressible::alphatWallFunction"
                walls_value="uniform 0"
                ;;
        esac

        # Build the inlet entry
        local inlet_block="        inlet
        {
            type            ${inlet_type};"
        [ -n "$inlet_value" ] && inlet_block="${inlet_block}
            value           ${inlet_value};"
        inlet_block="${inlet_block}
        }"

        # Build the outlet entry
        local outlet_block="        outlet
        {
            type            ${outlet_type};"
        [ -n "$outlet_value" ] && outlet_block="${outlet_block}
            value           ${outlet_value};"
        outlet_block="${outlet_block}
        }"

        # Build the walls entry
        local walls_block="        walls
        {
            type            ${walls_type};"
        [ -n "$walls_value" ] && walls_block="${walls_block}
            value           ${walls_value};"
        walls_block="${walls_block}
        }"

        cat > "${zero_dir}/${field}" <<BCEOF
FoamFile
{
    version     2.0;
    format      ascii;
    class       ${field_class};
    object      ${field};
}

dimensions      ${dimensions};

internalField   ${internal_value};

boundaryField
{
${inlet_block}
${outlet_block}
${walls_block}
}
BCEOF
    done
}

# ---------------------------------------------------------------------------
# Helper: patch constant/ directory files for OF11 compatibility
# LLM-generated cases often use old-style OpenFOAM format; OF11 changed
# transportProperties, turbulenceProperties, and thermophysicalProperties.
# ---------------------------------------------------------------------------
patch_constant_files() {
    local case_dir="$1"
    local app="$2"
    local const_dir="${case_dir}/constant"
    mkdir -p "$const_dir"

    # ---- 1. momentumTransport (OF11 renamed turbulenceProperties) ----
    if [ ! -f "${const_dir}/momentumTransport" ]; then
        if [ -f "${const_dir}/turbulenceProperties" ]; then
            cp "${const_dir}/turbulenceProperties" "${const_dir}/momentumTransport"
            sed -i 's/object[[:space:]]*turbulenceProperties/object      momentumTransport/' "${const_dir}/momentumTransport"
        else
            cat > "${const_dir}/momentumTransport" <<'MTEOF'
FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    object      momentumTransport;
}

simulationType  laminar;
MTEOF
        fi
    fi

    # ---- 2. gravity file (needed by buoyancy & multiphase solvers) ----
    case "$app" in
        buoyant*|interFoam|interPhaseChangeFoam|compressibleInterFoam)
            if [ ! -f "${const_dir}/g" ]; then
                cat > "${const_dir}/g" <<'GEOF'
FoamFile
{
    version     2.0;
    format      ascii;
    class       uniformDimensionedVectorField;
    object      g;
}

dimensions      [0 1 -2 0 0 0 0];
value           (0 -9.81 0);
GEOF
            fi
            ;;
    esac

    # ---- 3. Solver-family-specific constant/ patches ----
    case "$app" in
        # --- Incompressible solvers: fix transportProperties for OF11 ---
        simpleFoam|pimpleFoam|pisoFoam|icoFoam|buoyantBoussinesqSimpleFoam|buoyantBoussinesqPimpleFoam)
            local tp="${const_dir}/transportProperties"
            if [ -f "$tp" ] && ! grep -q 'viscosityModel' "$tp" 2>/dev/null; then
                # Extract nu value if present (old format: nu [dims] value;)
                local nu_val
                nu_val=$(grep -oP 'nu\s+\[.*?\]\s+\K[0-9eE.+-]+' "$tp" 2>/dev/null || echo "1e-06")
                cat > "$tp" <<TPEOF
FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    object      transportProperties;
}

viscosityModel  constant;
nu              [0 2 -1 0 0 0 0] ${nu_val};
TPEOF
            fi
            ;;

        # --- Compressible / buoyancy solvers: need thermophysicalProperties ---
        buoyantPimpleFoam|buoyantSimpleFoam|rhoSimpleFoam|rhoPimpleFoam|rhoCentralFoam|sonicFoam)
            if [ ! -f "${const_dir}/thermophysicalProperties" ]; then
                cat > "${const_dir}/thermophysicalProperties" <<'THEOF'
FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    object      thermophysicalProperties;
}

thermoType
{
    type            heRhoThermo;
    mixture         pureMixture;
    transport       const;
    thermo          hConst;
    equationOfState perfectGas;
    specie          specie;
    energy          sensibleEnthalpy;
}

mixture
{
    specie
    {
        molWeight   28.9;
    }
    thermodynamics
    {
        Cp          1005;
        Hf          0;
    }
    transport
    {
        mu          1.8e-05;
        Pr          0.7;
    }
}
THEOF
            fi
            ;;

        # --- Multiphase solvers: need phases in transportProperties ---
        interFoam|interPhaseChangeFoam)
            local tp="${const_dir}/transportProperties"
            if [ -f "$tp" ] && ! grep -q 'phases' "$tp" 2>/dev/null; then
                cat > "$tp" <<'MPEOF'
FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    object      transportProperties;
}

phases (water air);

water
{
    transportModel  Newtonian;
    nu              [0 2 -1 0 0 0 0] 1e-06;
    rho             [1 -3 0 0 0 0 0] 1000;
}

air
{
    transportModel  Newtonian;
    nu              [0 2 -1 0 0 0 0] 1.48e-05;
    rho             [1 -3 0 0 0 0 0] 1;
}

sigma           [1 0 -2 0 0 0 0] 0.07;
MPEOF
            fi
            ;;

        # --- Compressible multiphase ---
        compressibleInterFoam)
            # OF11 compressibleVoF expects:
            #   constant/phaseProperties       (phases list + sigma)
            #   constant/physicalProperties.water  (thermoType + mixture)
            #   constant/physicalProperties.air    (thermoType + mixture)
            # Remove old-style transportProperties to prevent OF11 auto-upgrade
            # which would overwrite our physicalProperties files.
            rm -f "${const_dir}/transportProperties"
            if [ ! -f "${const_dir}/phaseProperties" ]; then
                cat > "${const_dir}/phaseProperties" <<'PPEOF'
FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    object      phaseProperties;
}

phases (water air);

sigma   [1 0 -2 0 0 0 0] 0.07;
PPEOF
            fi
            if [ ! -f "${const_dir}/physicalProperties.water" ]; then
                cat > "${const_dir}/physicalProperties.water" <<'TWEOF'
FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    object      physicalProperties.water;
}

thermoType
{
    type            heRhoThermo;
    mixture         pureMixture;
    transport       const;
    thermo          hConst;
    equationOfState perfectFluid;
    specie          specie;
    energy          sensibleEnthalpy;
}

mixture
{
    specie
    {
        molWeight   18.0;
    }
    equationOfState
    {
        R           3000;
        rho0        1027;
    }
    thermodynamics
    {
        Cp          4195;
        Hf          0;
    }
    transport
    {
        mu          3.645e-4;
        Pr          2.289;
    }
}
TWEOF
            fi
            if [ ! -f "${const_dir}/physicalProperties.air" ]; then
                cat > "${const_dir}/physicalProperties.air" <<'TAEOF'
FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    object      physicalProperties.air;
}

thermoType
{
    type            heRhoThermo;
    mixture         pureMixture;
    transport       const;
    thermo          hConst;
    equationOfState perfectGas;
    specie          specie;
    energy          sensibleEnthalpy;
}

mixture
{
    specie
    {
        molWeight   28.9;
    }
    thermodynamics
    {
        Cp          1005;
        Hf          0;
    }
    transport
    {
        mu          1.8e-05;
        Pr          0.7;
    }
}
TAEOF
            fi
            ;;
    esac
}

# ---------------------------------------------------------------------------
# Helper: fix brace balance in fvSolution
# Some LLM outputs have unclosed solvers{} blocks, which swallows PIMPLE etc.
# Uses Python to check brace balance and insert missing closing braces.
# ---------------------------------------------------------------------------
fix_fvsolution_braces() {
    local case_dir="$1"
    local fvs="${case_dir}/system/fvSolution"
    [ -f "$fvs" ] || return 0

    python3 -c "
import sys, re
path = sys.argv[1]
with open(path) as f:
    lines = f.readlines()

# Find the 'solvers' block and check brace balance
output = []
depth = 0
in_header = True  # skip FoamFile header
header_depth = 0
for i, line in enumerate(lines):
    s = line.strip()
    if in_header:
        if s == '{':
            header_depth += 1
        elif s == '}':
            header_depth -= 1
            if header_depth == 0:
                in_header = False
        output.append(line)
        continue

    # Remove stray bare numbers/labels that cause 'wrong token type' errors
    if s and re.match(r'^[\d.]+\s*;?\s*$', s):
        continue

    # Count braces
    opens = line.count('{')
    closes = line.count('}')
    new_depth = depth + opens - closes

    # If depth would go negative, something is wrong - skip
    if new_depth < 0:
        output.append(line)
        depth = 0
        continue

    # If we're about to encounter a top-level keyword while depth > 0,
    # insert closing braces to balance
    if depth > 0 and opens == 0 and closes == 0:
        # Check if this line starts a top-level block
        if s in ('PIMPLE', 'SIMPLE', 'relaxationFactors', 'cache',
                 'potentialFlow', 'fieldBounds'):
            while depth > 0:
                output.append('}\n')
                depth -= 1

    output.append(line)
    depth = new_depth

# Close any remaining open braces at EOF
while depth > 0:
    output.append('}\n')
    depth -= 1

with open(path, 'w') as f:
    f.writelines(output)
" "$fvs" 2>/dev/null || true
}

# ---------------------------------------------------------------------------
# Helper: ensure fvSolution has pcorr solver entry (required by VoF solvers)
# OF11's incompressibleVoF module requires pcorr for pressure correction.
# ---------------------------------------------------------------------------
ensure_fvsolution_pcorr() {
    local case_dir="$1"
    local app="$2"
    local fvs="${case_dir}/system/fvSolution"
    [ -f "$fvs" ] || return 0

    # Only needed for VoF solvers
    case "$app" in
        inter[Ff]oam|interPhaseChange[Ff]oam|compressibleInter[Ff]oam) ;;
        *) return 0 ;;
    esac

    # Check if pcorr already defined
    if grep -q '"*pcorr' "$fvs" 2>/dev/null; then
        return 0
    fi

    # Insert pcorr solver entry inside the solvers block
    python3 -c "
import sys
path = sys.argv[1]
with open(path) as f:
    text = f.read()

# Find 'solvers' block opening and insert pcorr after the first '{'
import re
m = re.search(r'^solvers\\s*\\{', text, re.MULTILINE)
if m:
    insert_pos = m.end()
    pcorr_block = '''
    \"pcorr.*\"
    {
        solver          PCG;
        preconditioner  DIC;
        tolerance       1e-5;
        relTol          0;
    }
'''
    text = text[:insert_pos] + pcorr_block + text[insert_pos:]
    with open(path, 'w') as f:
        f.write(text)
" "$fvs" 2>/dev/null || true
}

# ---------------------------------------------------------------------------
# Helper: ensure fvSolution has runtime-required solver entries
# - alpha.water solver for VoF solvers (incompressibleVoF/compressibleVoF)
# - ".*Final" regex solver entries for transient solvers (rhoFinal etc.)
# - smoother entry for GAMG pressure solvers (required by OF11)
# ---------------------------------------------------------------------------
ensure_fvsolution_runtime_fields() {
    local case_dir="$1"
    local app="$2"
    local fvs="${case_dir}/system/fvSolution"
    [ -f "$fvs" ] || return 0

    python3 -c "
import re, sys
path = sys.argv[1]
app  = sys.argv[2]

with open(path) as f:
    text = f.read()

changed = False

# --- 1. Add alpha.water solver for VoF solvers ---
vof_solvers = ('interFoam', 'interPhaseChangeFoam', 'compressibleInterFoam')
if app in vof_solvers:
    if '\"alpha.water\"' not in text and \"'alpha.water'\" not in text:
        m = re.search(r'^solvers\\s*\\{', text, re.MULTILINE)
        if m:
            entry = '''
    \"alpha.water.*\"
    {
        nAlphaCorr      1;
        nAlphaSubCycles 2;
        cAlpha          1;
        MULESCorr       yes;
        nLimiterIter    3;
        solver          smoothSolver;
        smoother        symGaussSeidel;
        tolerance       1e-8;
        relTol          0;
    }
'''
            text = text[:m.end()] + entry + text[m.end():]
            changed = True

# --- 2. Add .*Final regex solver entry for transient solvers ---
# Transient solvers (PIMPLE) need e.g. pFinal, UFinal, rhoFinal etc.
transient_solvers = ('pimpleFoam', 'pisoFoam', 'icoFoam',
    'buoyantPimpleFoam', 'buoyantBoussinesqPimpleFoam',
    'rhoPimpleFoam', 'rhoCentralFoam', 'sonicFoam',
    'interFoam', 'interPhaseChangeFoam', 'compressibleInterFoam')
if app in transient_solvers:
    if '\".*Final\"' not in text and \"'.*Final'\" not in text and 'Final' not in text:
        # Insert after solvers { opening
        m = re.search(r'^solvers\s*\{', text, re.MULTILINE)
        if m:
            entry = '''
    \".*Final\"
    {
        solver          smoothSolver;
        smoother        symGaussSeidel;
        tolerance       1e-8;
        relTol          0;
    }
'''
            text = text[:m.end()] + entry + text[m.end():]
            changed = True

# --- 2b. Add core field solvers (p, p_rgh, U, rho, k, omega, etc.) if missing ---
buoyancy_solvers = ('buoyantPimpleFoam', 'buoyantBoussinesqPimpleFoam',
    'buoyantBoussinesqSimpleFoam', 'buoyantSimpleFoam')
prgh_solvers = ('buoyantPimpleFoam', 'buoyantBoussinesqPimpleFoam',
    'buoyantBoussinesqSimpleFoam', 'buoyantSimpleFoam',
    'interFoam', 'interPhaseChangeFoam', 'compressibleInterFoam')
compressible_solvers = ('rhoSimpleFoam', 'rhoPimpleFoam', 'rhoCentralFoam',
    'sonicFoam', 'buoyantPimpleFoam', 'buoyantSimpleFoam',
    'compressibleInterFoam')

# Determine which core fields this solver needs
core_fields = ['U']
if app in prgh_solvers:
    core_fields.append('p_rgh')
core_fields.append('p')
if app in compressible_solvers:
    core_fields.append('rho')
# Turbulence fields
core_fields.extend(['k', 'omega', 'epsilon', 'nuTilda'])

for tf in core_fields:
    # Check if field name already appears as a solver entry key (quoted or unquoted)
    quoted = '\"' + tf + '\"'
    if quoted in text:
        continue
    if re.search(r'^\s+' + re.escape(tf) + r'\s*$', text, re.MULTILINE):
        continue
    m = re.search(r'^solvers\s*\{', text, re.MULTILINE)
    if m:
        if tf in ('p', 'p_rgh'):
            entry = '''
    \"''' + tf + '''\"
    {
        solver          GAMG;
        smoother        GaussSeidel;
        tolerance       1e-7;
        relTol          0.01;
    }
'''
        else:
            entry = '''
    \"''' + tf + '''\"
    {
        solver          smoothSolver;
        smoother        symGaussSeidel;
        tolerance       1e-8;
        relTol          0.1;
    }
'''
        text = text[:m.end()] + entry + text[m.end():]
        changed = True

# --- 3. Ensure GAMG solvers have a smoother entry ---
# OF11 requires smoother for GAMG; LLMs sometimes omit it.
# Use regex approach: find each 'solver  GAMG;' and check if the enclosing
# block (up to the next '}') contains 'smoother'. If not, inject it.
import re as _re
parts = []
pos = 0
for m in _re.finditer(r'solver\s+GAMG\s*;', text):
    # Find the closing '}' of this solver block
    brace_start = m.end()
    close_pos = text.find('}', brace_start)
    if close_pos == -1:
        continue
    block_slice = text[brace_start:close_pos]
    if 'smoother' not in block_slice:
        # Inject smoother right after 'solver GAMG;'
        parts.append(text[pos:m.end()])
        parts.append('\n        smoother        GaussSeidel;')
        pos = m.end()
        changed = True
parts.append(text[pos:])
text = ''.join(parts)

# --- 4. Ensure all solver entries have maxIter (prevents 'max iterations exceeded') ---
parts2 = []
pos2 = 0
for m in _re.finditer(r'solver\s+(?:GAMG|smoothSolver|PCG|PBiCGStab|PBiCG)\s*;', text):
    brace_start = m.end()
    close_pos = text.find('}', brace_start)
    if close_pos == -1:
        continue
    block_slice = text[brace_start:close_pos]
    if 'maxIter' not in block_slice:
        parts2.append(text[pos2:m.end()])
        parts2.append('\n        maxIter         1000;')
        pos2 = m.end()
        changed = True
parts2.append(text[pos2:])
text = ''.join(parts2)

# --- 5. Increase any existing maxIter <= 100 to 1000 ---
def _bump_maxiter(m):
    if int(m.group(1)) <= 100:
        return 'maxIter         1000'
    return m.group(0)
text_new = _re.sub(r'maxIter\s+(\d+)', _bump_maxiter, text)
if text_new != text:
    text = text_new
    changed = True

if changed:
    with open(path, 'w') as f:
        f.write(text)
" "$fvs" "$app" 2>/dev/null || true
}

# ---------------------------------------------------------------------------
# Helper: sanitize LLM-generated OpenFOAM files (Stage 0)
# Zeroshot LLM outputs commonly have:
#   1. Config entries trapped inside FoamFile {} instead of at top level
#   2. Markdown text mixed into files (**heading**, ### heading, prose)
#   3. Hallucinated dict blocks in controlDict (turbulenceModel, momentum, etc.)
#   4. Non-standard deltaT names (deltaTRef, deltaTInitial, dtCo)
#   5. Missing required files (fvSchemes, fvSolution)
# This function restructures files so the existing fixers can work.
# Must run BEFORE patch_controldict.
# ---------------------------------------------------------------------------
sanitize_llm_output() {
    local work_dir="$1"
    local app="$2"
    local debug_log="${work_dir}/debug_fixers.log"

    python3 - "$work_dir" "$app" << 'SANITIZE_PYEOF' 2>>"$debug_log" || true
import sys, re, os

work_dir = sys.argv[1]
app = sys.argv[2]

def strip_markdown(text):
    """Remove markdown lines, prose, and hallucinated content from OpenFOAM files."""
    lines = text.split('\n')
    clean = []
    for line in lines:
        s = line.strip()
        if re.match(r'^\*\*', s): continue
        if re.match(r'^#+\s', s): continue
        if re.match(r'^\d+\.\s+[`\*\[]', s): continue
        if re.match(r'^---+\s*$', s): continue
        if re.match(r'^```', s): continue
        if re.match(r'^deltaT\s*=\s*\d', s): continue
        if re.match(r'^maxCourant', s, re.I): continue
        if re.match(r'^\+\+', s): continue
        if re.match(r'^#include\s', s): continue
        # Lines over 500 chars are hallucination loops
        if len(s) > 500: continue
        # Prose: starts with uppercase letter, 6+ words, no OF syntax chars
        if s and len(s.split()) >= 6 and not any(c in s for c in '{};'):
            if re.match(r'^[A-Z][a-z]', s):
                continue
        # Convert # comments to // comments (OF doesn't support #)
        if re.match(r'^#\s', s):
            line = line.replace('#', '//', 1)
        clean.append(line)
    return '\n'.join(clean)

def find_foamfile_end(text):
    """Return (header_text, rest_text) splitting at end of FoamFile {}."""
    m = re.search(r'FoamFile\s*\{', text)
    if not m:
        return None, text
    depth = 1
    pos = m.end()
    while pos < len(text) and depth > 0:
        if text[pos] == '{': depth += 1
        elif text[pos] == '}': depth -= 1
        pos += 1
    if depth != 0:
        return None, text
    return text[:pos], text[pos:]

def restructure_file(filepath):
    """Move entries from inside FoamFile {} to top level, strip markdown."""
    if not os.path.isfile(filepath):
        return False
    with open(filepath) as f:
        text = f.read()

    text = strip_markdown(text)

    m = re.search(r'FoamFile\s*\{', text)
    if not m:
        with open(filepath, 'w') as f:
            f.write(text)
        return False

    # Find matching close brace
    start = m.end()
    depth = 1
    pos = start
    while pos < len(text) and depth > 0:
        if text[pos] == '{': depth += 1
        elif text[pos] == '}': depth -= 1
        pos += 1
    if depth != 0:
        with open(filepath, 'w') as f:
            f.write(text)
        return False

    foamfile_inner = text[start:pos-1]
    after_foamfile = text[pos:].strip()

    # Separate metadata from content inside FoamFile
    meta_keys = {'version', 'format', 'class', 'object', 'location', 'note'}
    inner_lines = foamfile_inner.split('\n')
    meta_lines = []
    content_lines = []
    i = 0
    while i < len(inner_lines):
        line = inner_lines[i]
        s = line.strip()
        if not s or s.startswith('//') or s.startswith('/*'):
            i += 1
            continue
        km = re.match(r'^\s*(\w+)\b', s)
        if km and km.group(1) in meta_keys:
            meta_lines.append(line)
            i += 1
            continue
        # Dict block: keyword { ... } or keyword on one line, { on next
        if '{' in s:
            block_depth = s.count('{') - s.count('}')
            block_lines = [line]
            i += 1
            while i < len(inner_lines) and block_depth > 0:
                block_depth += inner_lines[i].count('{') - inner_lines[i].count('}')
                block_lines.append(inner_lines[i])
                i += 1
            content_lines.extend(block_lines)
            continue
        # Check if next non-blank line opens a block
        j = i + 1
        while j < len(inner_lines) and not inner_lines[j].strip():
            j += 1
        if j < len(inner_lines) and inner_lines[j].strip().startswith('{'):
            block_lines = [line]
            block_depth = 0
            i = j
            while i < len(inner_lines):
                block_depth += inner_lines[i].count('{') - inner_lines[i].count('}')
                block_lines.append(inner_lines[i])
                i += 1
                if block_depth <= 0:
                    break
            content_lines.extend(block_lines)
            continue
        # Simple key-value pair
        content_lines.append(line)
        i += 1

    # Check if there was real content inside FoamFile
    has_content = any(l.strip() and not l.strip().startswith('//')
                      for l in content_lines)
    if not has_content:
        # Only metadata — no restructuring needed, just write cleaned text
        with open(filepath, 'w') as f:
            f.write(text)
        return False

    # Rebuild the file
    header = 'FoamFile\n{\n'
    for ml in meta_lines:
        header += ml.rstrip() + '\n'
    header += '}\n\n'
    content = '\n'.join(content_lines).strip()
    if after_foamfile:
        content += '\n\n' + after_foamfile
    content = strip_markdown(content)

    with open(filepath, 'w') as f:
        f.write(header + content + '\n')
    print(f'[sanitize] Restructured {os.path.basename(filepath)}', file=sys.stderr)
    return True

# ---- Process all three system files ----
for fname in ['controlDict', 'fvSchemes', 'fvSolution']:
    fp = os.path.join(work_dir, 'system', fname)
    restructure_file(fp)
    # Fix 'format binary' -> 'format ascii' (LLMs sometimes claim binary but provide text)
    if os.path.isfile(fp):
        with open(fp) as f:
            t = f.read()
        t2 = re.sub(r'(\bformat\s+)binary\b', r'\1ascii', t)
        if t2 != t:
            with open(fp, 'w') as f:
                f.write(t2)

# ---- controlDict post-processing ----
cd_path = os.path.join(work_dir, 'system', 'controlDict')
if os.path.isfile(cd_path):
    with open(cd_path) as f:
        text = f.read()

    header_text, rest = find_foamfile_end(text)
    if header_text is None:
        header_text = ''

    # Remove hallucinated dict blocks (only 'functions {}' is valid in controlDict)
    rest_lines = rest.split('\n')
    clean_rest = []
    skip_block = False
    skip_depth = 0
    i = 0
    while i < len(rest_lines):
        line = rest_lines[i]
        s = line.strip()
        if skip_block:
            skip_depth += s.count('{') - s.count('}')
            if skip_depth <= 0:
                skip_block = False
            i += 1
            continue
        # Block on same line: keyword {
        bm = re.match(r'^(\w+)\s*\{', s)
        if bm and bm.group(1) not in ('functions',):
            skip_depth = s.count('{') - s.count('}')
            skip_block = skip_depth > 0
            i += 1
            continue
        # Block on next line: keyword\n{
        bm2 = re.match(r'^(\w+)\s*$', s)
        if bm2 and bm2.group(1) not in ('functions',):
            j = i + 1
            while j < len(rest_lines) and not rest_lines[j].strip():
                j += 1
            if j < len(rest_lines) and rest_lines[j].strip().startswith('{'):
                skip_block = True
                skip_depth = 0
                i += 1
                continue
        clean_rest.append(line)
        i += 1
    rest = '\n'.join(clean_rest)

    # Rename non-standard deltaT variants
    rest = re.sub(r'\bdeltaTRef\b', 'deltaT', rest)
    rest = re.sub(r'\bdeltaTInitial\b', 'deltaT', rest)
    rest = re.sub(r'\bdeltaTFinal\b', 'deltaT', rest)
    rest = re.sub(r'\bdtCo\b', 'deltaT', rest)
    rest = re.sub(r'\bpurgeWriteInterval\b', 'purgeWrite', rest)

    # Inject missing required entries
    required = [
        ('application',  f'application     {app};'),
        ('startFrom',    'startFrom       startTime;'),
        ('startTime',    'startTime       0;'),
        ('stopAt',       'stopAt          endTime;'),
        ('endTime',      'endTime         1;'),
        ('deltaT',       'deltaT          0.0001;'),
        ('writeControl',  'writeControl    timeStep;'),
        ('writeInterval', 'writeInterval   10000;'),
        ('purgeWrite',    'purgeWrite      0;'),
        ('writeFormat',   'writeFormat     ascii;'),
    ]
    for key, entry in required:
        if not re.search(r'\b' + key + r'\b', rest):
            rest += '\n' + entry

    with open(cd_path, 'w') as f:
        f.write(header_text + '\n' + rest.strip() + '\n')

# ---- Create missing fvSchemes with safe defaults ----
fvs_path = os.path.join(work_dir, 'system', 'fvSchemes')
if not os.path.isfile(fvs_path):
    with open(fvs_path, 'w') as f:
        f.write("""FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    object      fvSchemes;
}

ddtSchemes
{
    default         Euler;
}

gradSchemes
{
    default         Gauss linear;
}

divSchemes
{
    default         Gauss linear;
}

laplacianSchemes
{
    default         Gauss linear corrected;
}

interpolationSchemes
{
    default         linear;
}

snGradSchemes
{
    default         corrected;
}
""")
    print('[sanitize] Created missing fvSchemes with safe defaults', file=sys.stderr)

# ---- Create missing fvSolution with safe defaults ----
fvsol_path = os.path.join(work_dir, 'system', 'fvSolution')
if not os.path.isfile(fvsol_path):
    with open(fvsol_path, 'w') as f:
        f.write("""FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    object      fvSolution;
}

solvers
{
    "p.*"
    {
        solver          PCG;
        preconditioner  DIC;
        tolerance       1e-06;
        relTol          0.01;
    }
    "U.*"
    {
        solver          PBiCGStab;
        preconditioner  DILU;
        tolerance       1e-06;
        relTol          0.01;
    }
    "(k|epsilon|omega|nuTilda).*"
    {
        solver          PBiCGStab;
        preconditioner  DILU;
        tolerance       1e-06;
        relTol          0.01;
    }
}

PIMPLE
{
    nOuterCorrectors    1;
    nCorrectors         2;
    nNonOrthogonalCorrectors 1;
}

relaxationFactors
{
    equations
    {
        ".*"            0.7;
    }
}
""")
    print('[sanitize] Created missing fvSolution with safe defaults', file=sys.stderr)

# ---- Fix () -> {} in fvSolution (common LLM error) ----
try:
  fvsol_path = os.path.join(work_dir, 'system', 'fvSolution')
  if os.path.isfile(fvsol_path):
    with open(fvsol_path) as f:
        text = f.read()
    # Fix all ( ... ) -> { ... } for dict blocks (not just solvers)
    # Common in zeroshot: fields( U { ... } ), solvers( ... )
    text = re.sub(r'(\b\w+\s*)\(\s*$', r'\1{', text, flags=re.MULTILINE)
    text = re.sub(r'(solvers\s*)\(', r'\1{', text)
    text = re.sub(r'(fields\s*)\(', r'\1{', text)
    # Fix standalone ); -> }
    text = re.sub(r'^\s*\)\s*;?\s*$', '}', text, flags=re.MULTILINE)
    # Remove commas between dict entries: }, -> }
    text = re.sub(r'\}\s*,', '}', text)
    # Fix }; -> } (semicolons after closing braces are invalid in OF dicts)
    text = re.sub(r'\}\s*;', '}', text)
    # Fix solver blocks missing 'solver' keyword: add smoothSolver default
    lines = text.split('\n')
    out = []
    in_solver_block = False
    solver_depth = 0
    has_solver_kw = False
    block_start = 0
    for idx2, ln in enumerate(lines):
        out.append(ln)
        ls = ln.strip()
        if in_solver_block:
            solver_depth += ls.count('{') - ls.count('}')
            if 'solver' in ls and not ls.startswith('//'):
                has_solver_kw = True
            if solver_depth <= 0:
                if not has_solver_kw:
                    # Insert solver keyword after the opening brace
                    out.insert(block_start + 1, '        solver          smoothSolver;')
                    out.insert(block_start + 2, '        smoother        symGaussSeidel;')
                in_solver_block = False
        else:
            # Detect solver sub-block: "p" { or p_rgh { or "(U|k|...)" {
            if re.match(r'^\s*("[^"]*"|\w+)\s*$', ls):
                pass  # header only
            elif re.match(r'^\s*("[^"]*"|[Upk]\w*)\s*\{', ls):
                in_solver_block = True
                solver_depth = ls.count('{') - ls.count('}')
                has_solver_kw = False
                block_start = idx2
    text = '\n'.join(out)
    with open(fvsol_path, 'w') as f:
        f.write(text)
except Exception as e:
  print(f'[sanitize] Error in fvSolution ()→{{}} fix: {e}', file=sys.stderr)

# ---- Strip trailing junk, non-ASCII, brace-balance all system files ----
for fname in ['controlDict', 'fvSchemes', 'fvSolution']:
    fp = os.path.join(work_dir, 'system', fname)
    if not os.path.isfile(fp):
        continue
    with open(fp) as f:
        text = f.read()
    # Strip lines with non-ASCII characters (OF dicts must be pure ASCII)
    lines = text.split('\n')
    lines = [l for l in lines if all(ord(c) < 128 for c in l)]
    text = '\n'.join(lines)
    # Find FoamFile header end
    m = re.search(r'FoamFile\s*\{', text)
    if m:
        depth = 1
        pos = m.end()
        while pos < len(text) and depth > 0:
            if text[pos] == '{': depth += 1
            elif text[pos] == '}': depth -= 1
            pos += 1
        if depth == 0:
            hdr_end = pos
            rest = text[hdr_end:]
            # Find last position where brace depth returns to 0
            d = 0
            last_zero = 0
            ever_opened = False
            for i, ch in enumerate(rest):
                if ch == '{': d += 1; ever_opened = True
                elif ch == '}':
                    d -= 1
                    if d <= 0 and ever_opened:
                        last_zero = i + 1
                        d = 0
            if ever_opened and last_zero > 0:
                truncated = rest[:last_zero].rstrip()
                if len(truncated) < len(rest.rstrip()) - 5:
                    text = text[:hdr_end] + truncated + '\n'
                    print(f'[sanitize] Truncated trailing junk from {fname}', file=sys.stderr)
    # Brace balancing: add missing } if needed
    bd = 0
    for ch in text:
        if ch == '{': bd += 1
        elif ch == '}': bd -= 1
    if bd > 0:
        text = text.rstrip() + '\n' + '}\n' * bd
        print(f'[sanitize] Added {bd} closing brace(s) to {fname}', file=sys.stderr)
    with open(fp, 'w') as f:
        f.write(text)

# ---- VALIDATION FALLBACK: Replace hopelessly garbled files with safe defaults ----
DEFAULT_FVSCHEMES = """FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    object      fvSchemes;
}

ddtSchemes
{
    default         Euler;
}

gradSchemes
{
    default         Gauss linear;
}

divSchemes
{
    default         Gauss linear;
}

laplacianSchemes
{
    default         Gauss linear corrected;
}

interpolationSchemes
{
    default         linear;
}

snGradSchemes
{
    default         corrected;
}
"""

DEFAULT_FVSOLUTION = """FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    object      fvSolution;
}

solvers
{
    "p.*"
    {
        solver          PCG;
        preconditioner  DIC;
        tolerance       1e-06;
        relTol          0.01;
    }
    "U.*"
    {
        solver          PBiCGStab;
        preconditioner  DILU;
        tolerance       1e-06;
        relTol          0.01;
    }
    "(k|epsilon|omega|nuTilda).*"
    {
        solver          PBiCGStab;
        preconditioner  DILU;
        tolerance       1e-06;
        relTol          0.01;
    }
    "(T|h|e|rho).*"
    {
        solver          PBiCGStab;
        preconditioner  DILU;
        tolerance       1e-06;
        relTol          0.01;
    }
    "alpha.*"
    {
        solver          smoothSolver;
        smoother        symGaussSeidel;
        tolerance       1e-08;
        relTol          0;
    }
}

PIMPLE
{
    nOuterCorrectors    1;
    nCorrectors         2;
    nNonOrthogonalCorrectors 1;
}

relaxationFactors
{
    equations
    {
        ".*"            0.7;
    }
}
"""

fvs_path = os.path.join(work_dir, 'system', 'fvSchemes')
if os.path.isfile(fvs_path):
    with open(fvs_path) as f:
        text = f.read()
    required = ['ddtSchemes', 'gradSchemes', 'divSchemes', 'laplacianSchemes']
    if not any(s in text for s in required):
        with open(fvs_path, 'w') as f:
            f.write(DEFAULT_FVSCHEMES)
        print('[sanitize] fvSchemes has no standard sections, replaced with defaults', file=sys.stderr)

fvsol_path = os.path.join(work_dir, 'system', 'fvSolution')
if os.path.isfile(fvsol_path):
    with open(fvsol_path) as f:
        text = f.read()
    if 'solvers' not in text:
        with open(fvsol_path, 'w') as f:
            f.write(DEFAULT_FVSOLUTION)
        print('[sanitize] fvSolution has no solvers section, replaced with defaults', file=sys.stderr)
SANITIZE_PYEOF

    # Bail out gracefully if python failed
    return 0
}

# ---------------------------------------------------------------------------
# Helper: ensure missing turbulence div schemes are present in fvSchemes
# LLM-generated fvSchemes often miss div(phi,omega), div(phi,k), div(phi,epsilon)
# which are required at runtime when a k-omega or k-epsilon turbulence model is used.
# ---------------------------------------------------------------------------
ensure_turbulence_divschemes() {
    local case_dir="$1"
    local fvs="${case_dir}/system/fvSchemes"
    [ -f "$fvs" ] || return 0

    python3 -c "
import re, sys
path = sys.argv[1]
with open(path) as f:
    text = f.read()

# Required turbulence div schemes that the solver may request at runtime
required_divs = {
    'div(phi,k)':       'Gauss upwind',
    'div(phi,epsilon)': 'Gauss upwind',
    'div(phi,omega)':   'Gauss upwind',
    'div(phi,K)':       'Gauss upwind',
    'div(phi,nuTilda)': 'Gauss upwind',
    'div((nuEff*dev2(T(grad(U)))))':            'Gauss linear',
    'div(((rho*nuEff)*dev2(T(grad(U)))))':      'Gauss linear',
}

# Check which are missing
present = set()
for key in required_divs:
    if key in text:
        present.add(key)

missing = {k: v for k, v in required_divs.items() if k not in present}

if not missing:
    sys.exit(0)

# Find the divSchemes block and inject missing entries before its closing '}'
lines = text.split('\n')
output = []
in_div = False
pending_div = False
div_depth = 0
injected = False
for line in lines:
    s = line.strip()
    if not in_div and re.match(r'^divSchemes\\b', s):
        in_div = True
        div_depth = s.count('{') - s.count('}')
        if div_depth <= 0:
            # Header without '{' — mark pending
            pending_div = True
            in_div = False
            output.append(line)
            continue
        output.append(line)
        continue
    if not in_div and pending_div and '{' in s:
        in_div = True
        pending_div = False
        div_depth = 0  # Will be incremented in the if in_div block below
    if in_div:
        div_depth += line.count('{') - line.count('}')
        # Inject before the closing brace of divSchemes
        if div_depth <= 0 and not injected:
            for dk, dv in missing.items():
                output.append(f'    {dk}  {dv};')
            injected = True
            in_div = False
    output.append(line)

# If we couldn't find divSchemes block, append as standalone
if not injected:
    output.append('')
    output.append('divSchemes')
    output.append('{')
    output.append('    default         Gauss linear;')
    for dk, dv in missing.items():
        output.append(f'    {dk}  {dv};')
    output.append('}')

with open(path, 'w') as f:
    f.write('\n'.join(output))
" "$fvs" 2>/dev/null || true
}

# ---------------------------------------------------------------------------
# Helper: ensure fvSolution has PIMPLE dict (required by OF11 solver modules)
# OF11's incompressibleFluid always uses PIMPLE algorithm internally.
# ---------------------------------------------------------------------------
ensure_fvsolution_pimple() {
    local case_dir="$1"
    local fvs="${case_dir}/system/fvSolution"
    [ -f "$fvs" ] || return 0

    # Check for a top-level PIMPLE dict (allowing leading whitespace)
    if ! grep -qP '^\s*PIMPLE\b' "$fvs" 2>/dev/null; then
        # Check if SIMPLE or PISO dict exists — rename to PIMPLE
        if grep -qP '^\s*SIMPLE\b' "$fvs" 2>/dev/null; then
            sed -i -E 's/^([[:space:]]*)SIMPLE\b/\1PIMPLE/' "$fvs"
        elif grep -qP '^\s*PISO\b' "$fvs" 2>/dev/null; then
            sed -i -E 's/^([[:space:]]*)PISO\b/\1PIMPLE/' "$fvs"
        else
            # Append a minimal PIMPLE dict
            cat >> "$fvs" <<'PEOF'

PIMPLE
{
    nOuterCorrectors    1;
    nCorrectors         2;
    nNonOrthogonalCorrectors 1;
}
PEOF
        fi
    fi
}

# ---------------------------------------------------------------------------
# Helper: patch fvSchemes for OF11 compatibility
# 1. OF11 requires wallDist { method meshWave; } for turbulent solvers
# 2. 'bounded' is only valid as a prefix in divSchemes, not elsewhere
# ---------------------------------------------------------------------------
patch_fvschemes() {
    local case_dir="$1"
    local fvs="${case_dir}/system/fvSchemes"
    [ -f "$fvs" ] || return 0

    # 1. Add wallDist if missing
    if ! grep -q 'wallDist' "$fvs" 2>/dev/null; then
        cat >> "$fvs" <<'WDEOF'

wallDist
{
    method          meshWave;
}
WDEOF
    fi

    # 2. Fix 'bounded' misuse outside divSchemes, invalid grad schemes,
    #    ddt scheme case-sensitivity, and ensure grad(U) exists
    python3 -c "
import re, sys
path = sys.argv[1]
with open(path) as f:
    text = f.read()

# Known valid grad schemes (anything else is invalid as a grad scheme)
valid_grad = {'Gauss', 'leastSquares', 'pointCellsLeastSquares',
              'fourth', 'cellMDLimited', 'cellLimited', 'faceMDLimited',
              'faceLimited'}
# Known valid snGrad schemes
valid_sngrad = {'corrected', 'uncorrected', 'limited', 'orthogonal', 'faceCorrected'}

# ddt scheme case-sensitivity: OpenFOAM requires exact capitalisation
ddt_case_map = {
    'euler': 'Euler', 'cranknicolson': 'CrankNicolson',
    'cranknicholson': 'CrankNicolson', 'backward': 'backward',
    'steadystate': 'steadyState', 'localeuler': 'localEuler',
    'coeuler': 'CoEuler', 'slts': 'SLTS',
}

# Known valid div discretisation schemes (case-sensitive)
valid_div_schemes = {
    'linear', 'linearUpwind', 'upwind', 'limitedLinear',
    'vanLeer', 'vanAlbada', 'MUSCL', 'QUICK', 'SFCD',
    'midPoint', 'cubic', 'Gamma', 'limitedCubic',
    'filteredLinear', 'cellCoBlended', 'localBlended',
    'linearUpwindV', 'limitedLinearV', 'vanLeerV', 'vanAlbadaV',
    'SuperBee', 'Minmod',
}

lines = text.split('\\n')
output = []
section = ''
brace_depth = 0
pending_section = ''
for line in lines:
    stripped = line.strip()

    # Remove stray bare numbers/labels (e.g. lone '1') that cause parsing errors
    if (section or pending_section) and stripped and re.match(r'^[\\d.]+\\s*;?\\s*$', stripped):
        continue

    # Detect section headers (handles 'divSchemes', 'divSchemes {', 'divSchemes { // ...')
    m_sec = re.match(r'^(gradSchemes|divSchemes|laplacianSchemes|interpolationSchemes|snGradSchemes|wallDist|fluxRequired|ddtSchemes)\\b', stripped)
    if m_sec:
        section = m_sec.group(1)
        brace_depth = stripped.count('{') - stripped.count('}')
        if brace_depth <= 0:
            # Header-only line (no '{') — wait for next line
            pending_section = section
            section = ''
            brace_depth = 0
        else:
            pending_section = ''
    elif pending_section and '{' in stripped:
        # Opening brace on separate line for pending section
        section = pending_section
        pending_section = ''
        brace_depth = stripped.count('{') - stripped.count('}')
    elif section:
        brace_depth += stripped.count('{') - stripped.count('}')
        if brace_depth <= 0:
            section = ''
            brace_depth = 0

    # Replace 'default none;' with safe defaults (prevents crashes from missing schemes)
    if brace_depth >= 1 and stripped.startswith('default'):
        safe_defaults = {
            'divSchemes':           'default         Gauss linear;',
            'laplacianSchemes':     'default         Gauss linear corrected;',
            'snGradSchemes':        'default         corrected;',
            'interpolationSchemes': 'default         linear;',
        }
        if section in safe_defaults and re.match(r'^\\s*default\\s+none\\s*;', line):
            line = re.sub(r'default\\s+none\\s*;', safe_defaults[section] + ';' if not safe_defaults[section].endswith(';') else safe_defaults[section], line)

    # Fix ddt scheme case-sensitivity (e.g. euler -> Euler)
    if section == 'ddtSchemes' and brace_depth >= 1:
        s = line.strip()
        if s and not s.startswith('//'):
            parts = s.split()
            if len(parts) >= 2:
                scheme_raw = parts[1].rstrip(';')
                canonical = ddt_case_map.get(scheme_raw.lower())
                if canonical and scheme_raw != canonical:
                    line = line.replace(scheme_raw, canonical, 1)

    # Fix bounded misuse in non-div sections
    if section in ('gradSchemes', 'laplacianSchemes') and brace_depth >= 1:
        line = re.sub(r'\\bbounded\\s+', '', line)
    if section == 'snGradSchemes' and brace_depth >= 1:
        line = re.sub(r'\\bbounded\\b', 'corrected', line)

    # Fix trailing numbers in laplacianSchemes
    if section == 'laplacianSchemes' and brace_depth >= 1:
        line = re.sub(r'(Gauss\\s+linear\\s+corrected)\\s+[\\d.]+(?:\\s+[\\d.]+)*', r'\\1', line)

    # Fix invalid grad schemes: replace unknown scheme with 'Gauss linear'
    if section == 'gradSchemes' and brace_depth >= 1:
        s = line.strip()
        if s and not s.startswith('//'):
            # Check for entries with invalid scheme (including default)
            m = re.match(r'(\\s*\\S+\\s+)(\\S+)(.*)', line)
            if m:
                scheme_word = m.group(2).rstrip(';')
                if scheme_word == 'none' and s.startswith('default'):
                    # default none -> default Gauss linear (prevents missing grad errors)
                    line = m.group(1) + 'Gauss linear;'
                elif scheme_word not in valid_grad and scheme_word != 'none':
                    line = m.group(1) + 'Gauss linear;'

    # Fix invalid snGrad schemes
    if section == 'snGradSchemes' and brace_depth >= 1:
        s = line.strip()
        if s and not s.startswith('//'):
            parts = s.split()
            if len(parts) >= 2:
                scheme = parts[1].rstrip(';')
                if scheme not in valid_sngrad and scheme != 'none':
                    line = re.sub(r'(\\s*\\S+\\s+)\\S+', r'\\1corrected;', line)

    # Fix invalid laplacian schemes: must start with 'Gauss'
    if section == 'laplacianSchemes' and brace_depth >= 1:
        s = line.strip()
        if s and not s.startswith('//') and not s.startswith('}'):
            parts = s.split()
            if len(parts) >= 2:
                scheme = parts[1].rstrip(';')
                if scheme != 'Gauss' and scheme != 'none':
                    # Replace entire scheme with valid default
                    line = re.sub(r'(\\s*\\S+\\s+).*', r'\\1Gauss linear corrected;', line)

    # Fix invalid div discretisation schemes
    if section == 'divSchemes' and brace_depth >= 1:
        s = line.strip()
        if s and not s.startswith('//') and not s.startswith('}'):
            # Case 1: div(...) Gauss <subscheme> [args]; — check sub-scheme validity
            m2 = re.search(r'Gauss\\s+(\\S+)', line)
            if m2:
                disc = m2.group(1).rstrip(';')
                if disc not in valid_div_schemes and disc != 'linear' and not disc.startswith('bounded'):
                    # Replace entire scheme+args with safe 'upwind'
                    line = re.sub(r'Gauss\\s+\\S+(\\s+\\S+)*\\s*;', 'Gauss upwind;', line)
            # Case 2: div(...) Gauss; — bare Gauss without sub-scheme
            elif re.search(r'Gauss\\s*;', line):
                line = re.sub(r'Gauss\\s*;', 'Gauss linear;', line)
            # Case 3: div(...)  <non-Gauss>; — missing Gauss prefix entirely
            elif re.match(r'\\s*div\\(', line):
                m3 = re.match(r'(\\s*div\\([^)]+\\))\\s+(.*)', line)
                if m3:
                    scheme_part = m3.group(2).rstrip(';').strip()
                    if scheme_part and scheme_part != 'Gauss' and 'Gauss' not in scheme_part:
                        line = m3.group(1) + '  Gauss upwind;'

            # Case 4: Strip trailing bare numbers from schemes that don't accept them
            # e.g. 'Gauss linear 1;' -> 'Gauss linear;', 'Gauss upwind 0.5;' -> 'Gauss upwind;'
            no_coeff = {'linear', 'upwind', 'QUICK', 'midPoint', 'cubic', 'SFCD', 'MUSCL'}
            m4 = re.search(r'Gauss\\s+(\\S+)\\s+[\\d.]+\\s*;', line)
            if m4 and m4.group(1) in no_coeff:
                line = re.sub(r'(Gauss\\s+\\S+)\\s+[\\d.]+\\s*;', r'\\1;', line)

            # Case 5: default line with scheme that isn't 'Gauss <sub>;' — force to Gauss linear
            if stripped.startswith('default') and 'Gauss' not in line and 'none' not in line:
                line = re.sub(r'(default\\s+).*', r'\\1Gauss linear;', line)

    output.append(line)

with open(path, 'w') as f:
    f.write('\\n'.join(output))
" "$fvs" 2>/dev/null || true
}

# ---------------------------------------------------------------------------
# Helper: patch controlDict for short run (uses sed for reliability)
# Must run BEFORE blockMesh — blockMesh reads controlDict too.
# ---------------------------------------------------------------------------
patch_controldict() {
    local case_dir="$1"
    local cd_path="${case_dir}/system/controlDict"

    [ -f "$cd_path" ] || return 1

    # Read existing application
    local app
    app=$(grep -oP 'application\s+\K\w+' "$cd_path" | head -1)

    # Patch time controls with sed (foamDictionary -set can fail silently)
    sed -i 's/startFrom[[:space:]]\+.*/startFrom       startTime;/' "$cd_path"
    sed -i 's/startTime[[:space:]]\+.*/startTime       0;/' "$cd_path"
    sed -i 's/stopAt[[:space:]]\+.*/stopAt          endTime;/' "$cd_path"
    sed -i 's/endTime[[:space:]]\+.*/endTime         1;/' "$cd_path"
    sed -i 's/deltaT[[:space:]]\+.*/deltaT          0.0001;/' "$cd_path"
    sed -i 's/writeControl[[:space:]]\+.*/writeControl    timeStep;/' "$cd_path"
    sed -i 's/writeInterval[[:space:]]\+.*/writeInterval   10000;/' "$cd_path"
    sed -i 's/purgeWrite[[:space:]]\+.*/purgeWrite      0;/' "$cd_path"

    # Add adjustTimeStep for transient solvers (prevents FPE from CFL blowup)
    case "$app" in
        simpleFoam|rhoSimpleFoam|buoyantSimpleFoam|buoyantBoussinesqSimpleFoam|potentialFoam|laplacianFoam)
            ;; # steady-state — skip
        *)
            if ! grep -q 'adjustTimeStep' "$cd_path" 2>/dev/null; then
                echo 'adjustTimeStep  yes;' >> "$cd_path"
                echo 'maxCo           1.0;' >> "$cd_path"
                echo 'maxDeltaT       0.01;' >> "$cd_path"
            fi
            # VoF solvers need maxAlphaCo when adjustTimeStep is on
            case "$app" in
                interFoam|compressibleInterFoam|interPhaseChangeFoam)
                    if ! grep -q 'maxAlphaCo' "$cd_path" 2>/dev/null; then
                        echo 'maxAlphaCo      0.5;' >> "$cd_path"
                    fi
                    ;;
            esac
            ;;
    esac

    echo "$app"
}

# ---------------------------------------------------------------------------
# Helper: map traditional solver name to OF11 Foundation solver module
# OF11 Foundation replaced individual solver binaries with foamRun -solver <module>
# ---------------------------------------------------------------------------
app_to_of11_solver() {
    case "$1" in
        icoFoam|pisoFoam|pimpleFoam|simpleFoam)
            echo "incompressibleFluid" ;;
        buoyantBoussinesqSimpleFoam|buoyantBoussinesqPimpleFoam)
            echo "incompressibleFluid" ;;
        buoyantSimpleFoam|buoyantPimpleFoam)
            echo "fluid" ;;
        rhoSimpleFoam|rhoPimpleFoam|rhoCentralFoam|sonicFoam)
            echo "fluid" ;;
        interFoam|interPhaseChangeFoam)
            echo "incompressibleVoF" ;;
        compressibleInterFoam)
            echo "compressibleVoF" ;;
        laplacianFoam)
            echo "functions" ;;
        potentialFoam)
            echo "functions" ;;
        scalarTransportFoam)
            echo "functions" ;;
        *)
            echo "" ;;
    esac
}

# ---------------------------------------------------------------------------
# Main loop — writes JSONL (one JSON record per line), converted at end
# ---------------------------------------------------------------------------

TMPJSONL=$(mktemp)
> "$TMPJSONL"
n_processed=0
n_mesh_ok=0
n_init_ok=0
n_steps_ok=0

for case_dir in "${CASES_DIR}"/*/; do
    [ -d "$case_dir" ] || continue
    case_name="$(basename "$case_dir")"

    [ $n_processed -ge $MAX_CASES ] && break
    n_processed=$((n_processed + 1))

    echo -n "  [${n_processed}/${MAX_CASES}] ${case_name} ... "

    # Detect application
    cd_path="${case_dir}/system/controlDict"
    if [ ! -f "$cd_path" ]; then
        echo "SKIP (no controlDict)"
        python3 -c "import json,sys;print(json.dumps({'case':sys.argv[1],'stage':'skip','error':'no controlDict'}))" "$case_name" >> "$TMPJSONL"
        continue
    fi

    app=$(grep -oP 'application\s+\K\w+' "$cd_path" 2>/dev/null | head -1 || echo "")
    if [ -z "$app" ]; then
        echo "SKIP (no application keyword)"
        python3 -c "import json,sys;print(json.dumps({'case':sys.argv[1],'stage':'skip','error':'no application keyword'}))" "$case_name" >> "$TMPJSONL"
        continue
    fi

    # Normalize solver name (fix LLM case-sensitivity errors)
    app_orig="$app"
    app=$(normalize_app "$app")
    if [ "$app" != "$app_orig" ]; then
        echo -n "(fixed: ${app_orig} -> ${app}) "
    fi

    # Check if the solver binary exists (skip check for foamRun mode)
    if [ $USE_FOAMRUN -eq 0 ]; then
        if ! command -v "$app" &>/dev/null; then
            echo "SKIP (solver '${app}' not found)"
            python3 -c "import json,sys;print(json.dumps({'case':sys.argv[1],'application':sys.argv[2],'stage':'skip','error':'solver not found'}))" "$case_name" "$app" >> "$TMPJSONL"
            continue
        fi
    fi

    # --- Work in a temporary copy so we don't pollute the original ---
    work_dir=$(mktemp -d)
    debug_log="${work_dir}/debug_fixers.log"
    cp -r "${case_dir}"/* "$work_dir"/
    # Backup original controlDict
    cp "${case_dir}/system/controlDict" "$work_dir/system/controlDict.orig"

    # Fix application name in the working copy's controlDict (for foamRun)
    if [ "$app" != "$app_orig" ]; then
        sed -i "s/application[[:space:]]*${app_orig}/application    ${app}/" "$work_dir/system/controlDict"
    fi

    # Stage 0: Sanitize LLM-generated file structure (REPAIR MODE ONLY)
    # Moves entries trapped inside FoamFile {} to top level, strips markdown,
    # removes hallucinated dict blocks, injects missing required entries,
    # creates missing fvSchemes/fvSolution with safe defaults.
    if [ "$MODE" = "repair" ]; then
        sanitize_llm_output "$work_dir" "$app"
    fi

    # Stage 1: Patch controlDict FIRST (fixes writeControl, deltaT, etc.)
    # Must happen before blockMesh — blockMesh also reads controlDict and will
    # fail on invalid writeControl enum values from LLM-generated files.
    patch_controldict "$work_dir" > /dev/null 2>&1

    # Stage 1b: For OF11 Foundation — inject 'solver' keyword into controlDict.
    # foamRun reads 'solver' (not 'application') from controlDict to know which
    # solver module to load.  LLM-generated files only have 'application'.
    if [ $USE_FOAMRUN -eq 1 ]; then
        of11_solver=$(app_to_of11_solver "$app")
        if [ -n "$of11_solver" ]; then
            cd_work="${work_dir}/system/controlDict"
            if grep -q '^[[:space:]]*solver[[:space:]]' "$cd_work" 2>/dev/null; then
                sed -i "s/^[[:space:]]*solver[[:space:]].*/solver          $of11_solver;/" "$cd_work"
            else
                sed -i "/^[[:space:]]*application/a\\solver          $of11_solver;" "$cd_work"
            fi
        fi
    fi

    # Stage 2: Create minimal mesh
    create_blockmesh "$work_dir"
    mesh_log="${work_dir}/log.blockMesh"
    (timeout "$TIMEOUT" blockMesh -case "$work_dir" > "$mesh_log" 2>&1) 2>/dev/null && mesh_ok=1 || mesh_ok=0

    if [ $mesh_ok -eq 0 ]; then
        echo "MESH_FAIL"
        python3 -c "
import json, sys
try:
    err = open(sys.argv[3]).read().strip().split('\\n')[-5:]
    err = ' '.join(err)[:300]
except: err = 'log read error'
print(json.dumps({'case':sys.argv[1],'application':sys.argv[2],'stage':'mesh',
    'mesh_ok':False,'init_ok':None,'steps_ok':None,'error':err}))
" "$case_name" "$app" "$mesh_log" >> "$TMPJSONL"
        rm -rf "$work_dir"
        continue
    fi
    n_mesh_ok=$((n_mesh_ok + 1))

    # Stage 3: Create boundary conditions
    create_boundary_conditions "$work_dir" "$app"

    # Stage 3b: Patch constant/ files for OF11 compatibility
    patch_constant_files "$work_dir" "$app"

    # ── Repair-burden logging: snapshot files before any fixes ────────────
    _rb_fvs_pre=$(md5sum "${work_dir}/system/fvSchemes" 2>/dev/null | cut -d' ' -f1 || echo "none")
    _rb_fvsol_pre=$(md5sum "${work_dir}/system/fvSolution" 2>/dev/null | cut -d' ' -f1 || echo "none")
    _rb_brace=false; _rb_compat_fvs=false; _rb_compat_fvsol=false
    _rb_content_fvs=false; _rb_content_fvsol=false
    _rb_replaced_fvs=false; _rb_replaced_fvsol=false

    # ── Repair-only pre-compat: brace + structure repair ──────────────────
    if [ "$MODE" = "repair" ]; then

    # Stage 3c-repair: Fix fvSolution brace balance (must run before compat stages)
    fix_fvsolution_braces "$work_dir"
    # Sed fallback: remove stray bare number lines from fvSolution
    if [ -f "${work_dir}/system/fvSolution" ]; then
        sed -i -E '/^[[:space:]]*[0-9]+\.?[0-9]*[[:space:]]*;?[[:space:]]*$/d' "${work_dir}/system/fvSolution"
    fi

    # Repair-burden: check if brace repair changed anything
    _rb_fvsol_post_brace=$(md5sum "${work_dir}/system/fvSolution" 2>/dev/null | cut -d' ' -f1 || echo "none")
    [ "$_rb_fvsol_pre" != "$_rb_fvsol_post_brace" ] && _rb_brace=true

    fi  # end repair-only pre-compat

    # ── Compatibility stages (compat + repair): OF11 schema fixes ─────────
    if [ "$MODE" = "repair" ] || [ "$MODE" = "compat" ]; then

    # Snapshot before compat stages
    _rb_fvs_pre_compat=$(md5sum "${work_dir}/system/fvSchemes" 2>/dev/null | cut -d' ' -f1 || echo "none")
    _rb_fvsol_pre_compat=$(md5sum "${work_dir}/system/fvSolution" 2>/dev/null | cut -d' ' -f1 || echo "none")

    # Stage 3c-compat: Ensure PIMPLE dict exists (SIMPLE/PISO→PIMPLE, or append)
    ensure_fvsolution_pimple "$work_dir"

    # Stage 3c2: Add pcorr solver for VoF solvers (OF11 requirement)
    ensure_fvsolution_pcorr "$work_dir" "$app"

    # Stage 3c3: Add alpha.water, rhoFinal, smoother entries (OF11 runtime fields)
    ensure_fvsolution_runtime_fields "$work_dir" "$app"

    # Stage 3d: Patch fvSchemes for OF11 (wallDist, bounded keyword, ddt case)
    patch_fvschemes "$work_dir"

    # Repair-burden: check if compat stages changed anything
    _rb_fvs_post_compat=$(md5sum "${work_dir}/system/fvSchemes" 2>/dev/null | cut -d' ' -f1 || echo "none")
    _rb_fvsol_post_compat=$(md5sum "${work_dir}/system/fvSolution" 2>/dev/null | cut -d' ' -f1 || echo "none")
    [ "$_rb_fvs_pre_compat" != "$_rb_fvs_post_compat" ] && _rb_compat_fvs=true
    [ "$_rb_fvsol_pre_compat" != "$_rb_fvsol_post_compat" ] && _rb_compat_fvsol=true

    fi  # end compat stages

    # ── Content-repair stages (repair only): fix broken content ───────────
    if [ "$MODE" = "repair" ]; then

    # Snapshot before content repair
    _rb_fvs_pre_content=$(md5sum "${work_dir}/system/fvSchemes" 2>/dev/null | cut -d' ' -f1 || echo "none")
    _rb_fvsol_pre_content=$(md5sum "${work_dir}/system/fvSolution" 2>/dev/null | cut -d' ' -f1 || echo "none")

    # Stage 3d2: Fallback sed fixes for fvSchemes (catches cases python fixer missed)
    fvs_path="${work_dir}/system/fvSchemes"
    if [ -f "$fvs_path" ]; then
        # Fix bare 'Gauss;' or 'Gauss ;' → 'Gauss linear;' (POSIX-compatible patterns)
        sed -i 's/Gauss[[:space:]]*;/Gauss linear;/g' "$fvs_path"
        # Fix stray bare numbers in scheme positions: 'default 1;' → 'default Gauss linear;'
        sed -i -E 's/^([[:space:]]*(default|div\([^)]*\)|laplacian\([^)]*\)|grad\([^)]*\))[[:space:]]+)[0-9]+[[:space:]]*;/\1Gauss linear;/g' "$fvs_path"
        # Remove lone bare number lines (e.g. just '1' or '1;' on a line)
        sed -i -E '/^[[:space:]]*[0-9]+\.?[0-9]*[[:space:]]*;?[[:space:]]*$/d' "$fvs_path"

        # --- KEY FIX: Replace 'default none;' → safe defaults (sed, no Python needed) ---
        # This catches the case where the Python fixer crashed and left 'default none;'
        # We use a range-based sed: find section header, then replace 'default none' within it
        sed -i '/divSchemes/,/}/{s/default[[:space:]]*none[[:space:]]*;/default         Gauss linear;/;}' "$fvs_path"
        sed -i '/laplacianSchemes/,/}/{s/default[[:space:]]*none[[:space:]]*;/default         Gauss linear corrected;/;}' "$fvs_path"
        sed -i '/gradSchemes/,/}/{s/default[[:space:]]*none[[:space:]]*;/default         Gauss linear;/;}' "$fvs_path"
        sed -i '/snGradSchemes/,/}/{s/default[[:space:]]*none[[:space:]]*;/default         corrected;/;}' "$fvs_path"

        # --- Remove 'bounded' from gradSchemes (invalid there, only valid in divSchemes) ---
        sed -i '/gradSchemes/,/}/{s/[[:space:]]*bounded[[:space:]]*/ /;}' "$fvs_path"

        # --- Fix invalid snGradSchemes entries: 'limited vanLeer' → 'corrected' ---
        sed -i '/snGradSchemes/,/}/{s/limited[[:space:]]*vanLeer/corrected/g;}' "$fvs_path"
        sed -i '/snGradSchemes/,/}/{s/limited[[:space:]]*linear/corrected/g;}' "$fvs_path"

        # --- Remove non-standard top-level blocks that LLMs hallucinate in fvSchemes ---
        # These blocks (alpha2Eqn, turbulenceModel*, etc.) confuse OF11's parser
        # Only removes blocks at TOP LEVEL (brace depth 0), leaves section contents alone
        python3 -c "
import sys, re
path = sys.argv[1]
with open(path) as f:
    text = f.read()
valid_sections = {'FoamFile', 'ddtSchemes', 'gradSchemes', 'divSchemes',
    'laplacianSchemes', 'interpolationSchemes', 'snGradSchemes', 'wallDist',
    'fluxRequired', 'oversetInterpolation', 'oversetInterpolationSuppressed'}
lines = text.split('\n')
output = []
depth = 0
skip_block = False
skip_depth = 0
i = 0
while i < len(lines):
    line = lines[i]
    s = line.strip()
    line_opens = s.count('{')
    line_closes = s.count('}')
    if skip_block:
        skip_depth += line_opens - line_closes
        if skip_depth <= 0:
            skip_block = False
        i += 1
        continue
    if depth == 0 and s and not s.startswith('{') and not s.startswith('}'):
        m = re.match(r'^(\w+)', s)
        if m and m.group(1) not in valid_sections:
            if '{' in s:
                skip_block = True
                skip_depth = line_opens - line_closes
                if skip_depth <= 0:
                    skip_block = False
                i += 1
                continue
            else:
                # Peek at next non-blank line to distinguish block header from stray entry
                j = i + 1
                while j < len(lines) and not lines[j].strip():
                    j += 1
                if j < len(lines) and lines[j].strip().startswith('{'):
                    # Multi-line block header — skip entire block
                    skip_block = True
                    skip_depth = 0
                    i += 1
                    continue
                else:
                    # Standalone stray entry — skip just this one line
                    i += 1
                    continue
    depth += line_opens - line_closes
    if depth < 0:
        depth = 0
    output.append(line)
    i += 1
with open(path, 'w') as f:
    f.write('\n'.join(output))
" "$fvs_path" 2>>"$debug_log" || true

        # Ensure all critical scheme sections have a default (catches missing + 'default none')
        python3 -c "
import sys, re
path = sys.argv[1]
with open(path) as f:
    text = f.read()
changed = False
for sec_name, sec_default in [('divSchemes', 'default Gauss linear;'),
                               ('laplacianSchemes', 'default Gauss linear corrected;'),
                               ('gradSchemes', 'default Gauss linear;'),
                               ('snGradSchemes', 'default corrected;')]:
    m = re.search(sec_name + r'[^{]*\{', text)
    if m:
        depth = 1
        pos = m.end()
        while pos < len(text) and depth > 0:
            if text[pos] == '{': depth += 1
            elif text[pos] == '}': depth -= 1
            pos += 1
        block = text[m.end():pos-1]
        # Fix: also replace if default is 'none'
        if 'default' not in block:
            text = text[:m.end()] + '\n    ' + sec_default + text[m.end():]
            changed = True
        elif re.search(r'default\s+none', block):
            text = text[:m.end()] + block.replace('default', '// default-none-removed', 1) + text[pos-1:]
            text = text[:m.end()] + '\n    ' + sec_default + text[m.end():]
            changed = True
if changed:
    with open(path, 'w') as f:
        f.write(text)
" "$fvs_path" 2>>"$debug_log" || true
    fi

    # Stage 3d3: Fallback sed fixes for fvSolution (stray numbers, missing entries)
    fvsol_path="${work_dir}/system/fvSolution"
    if [ -f "$fvsol_path" ]; then
        # Remove lone bare number lines that cause 'wrong token type' errors
        sed -i -E '/^[[:space:]]*[0-9]+\.?[0-9]*[[:space:]]*;?[[:space:]]*$/d' "$fvsol_path"
        # Fix 'solver 1;' → 'solver smoothSolver;' (number where word expected)
        sed -i -E 's/^([[:space:]]*solver[[:space:]]+)[0-9]+[[:space:]]*;/\1smoothSolver;/' "$fvsol_path"
        # Fix 'preconditioner 1;' → 'preconditioner DILU;'
        sed -i -E 's/^([[:space:]]*preconditioner[[:space:]]+)[0-9]+[[:space:]]*;/\1DILU;/' "$fvsol_path"
        # Fix 'smoother 1;' → 'smoother GaussSeidel;'
        sed -i -E 's/^([[:space:]]*smoother[[:space:]]+)[0-9]+[[:space:]]*;/\1GaussSeidel;/' "$fvsol_path"
        # Nuclear cleanup: replace any remaining bare numbers after keywords that expect words
        # This catches patterns like 'keyword 1 ;' or 'keyword 1;' embedded in solver blocks
        python3 -c "
import sys, re
path = sys.argv[1]
with open(path) as f:
    lines = f.readlines()
word_keys = {'solver', 'preconditioner', 'smoother', 'agglomerator', 'cacheAgglomeration',
             'mergeLevels', 'nCellsInCoarsestLevel'}
output = []
for line in lines:
    s = line.strip()
    # Skip bare number lines
    if re.match(r'^[\d.]+\s*;?\s*$', s):
        continue
    # Fix word-expecting keywords that got a number value
    m = re.match(r'^(\s*)(\w+)(\s+)(\d+)(\s*;.*)$', line)
    if m and m.group(2) in word_keys:
        fixes = {'solver': 'smoothSolver', 'preconditioner': 'DILU',
                 'smoother': 'GaussSeidel', 'agglomerator': 'faceAreaPair',
                 'cacheAgglomeration': 'true', 'mergeLevels': '1',
                 'nCellsInCoarsestLevel': '10'}
        line = m.group(1) + m.group(2) + m.group(3) + fixes.get(m.group(2), m.group(4)) + m.group(5) + '\n'
    output.append(line)
with open(path, 'w') as f:
    f.writelines(output)
" "$fvsol_path" 2>>"$debug_log" || true
        # Fix tolerance/relTol with word values instead of numbers
        sed -i -E 's/^([[:space:]]*tolerance[[:space:]]+)[a-zA-Z(][^;]*;/\1    1e-06;/' "$fvsol_path"
        sed -i -E 's/^([[:space:]]*relTol[[:space:]]+)[a-zA-Z(][^;]*;/\1    0.01;/' "$fvsol_path"
    fi

    # Stage 3e: Inject missing turbulence div schemes into fvSchemes
    ensure_turbulence_divschemes "$work_dir"

    # Stage 3f: FINAL safety pass — pure sed, no Python dependency
    # Runs after everything else, catches any gaps left by ALL previous fixers
    fvs_final="${work_dir}/system/fvSchemes"
    if [ -f "$fvs_final" ]; then
        # 1. One final Gauss; → Gauss linear; sweep
        sed -i 's/Gauss[[:space:]]*;/Gauss linear;/g' "$fvs_final"

        # 2. One final 'default none' sweep across ALL sections
        sed -i '/divSchemes/,/}/{s/default[[:space:]]*none[[:space:]]*;/default         Gauss linear;/;}' "$fvs_final"
        sed -i '/laplacianSchemes/,/}/{s/default[[:space:]]*none[[:space:]]*;/default         Gauss linear corrected;/;}' "$fvs_final"
        sed -i '/gradSchemes/,/}/{s/default[[:space:]]*none[[:space:]]*;/default         Gauss linear;/;}' "$fvs_final"
        sed -i '/snGradSchemes/,/}/{s/default[[:space:]]*none[[:space:]]*;/default         corrected;/;}' "$fvs_final"

        # 3. 'bounded' removal from all non-div sections (only valid in divSchemes)
        sed -i '/gradSchemes/,/}/{s/[[:space:]]*bounded[[:space:]]*/ /;}' "$fvs_final"
        sed -i '/laplacianSchemes/,/}/{s/[[:space:]]*bounded[[:space:]]*/ /;}' "$fvs_final"
        sed -i '/snGradSchemes/,/}/{s/[[:space:]]*bounded[[:space:]]*/ /;}' "$fvs_final"
        sed -i '/interpolationSchemes/,/}/{s/[[:space:]]*bounded[[:space:]]*/ /;}' "$fvs_final"

        # 4. Fix invalid snGradSchemes
        sed -i '/snGradSchemes/,/}/{s/limited[[:space:]]*vanLeer/corrected/g;}' "$fvs_final"
        sed -i '/snGradSchemes/,/}/{s/limited[[:space:]]*linear/corrected/g;}' "$fvs_final"

        # 5. Ensure critical sections exist (pure sed check + append)
        for sec_pair in 'ddtSchemes:default Euler;' 'gradSchemes:default Gauss linear;' \
                        'divSchemes:default Gauss linear;' 'laplacianSchemes:default Gauss linear corrected;' \
                        'snGradSchemes:default corrected;' 'interpolationSchemes:default linear;'; do
            sec_name="${sec_pair%%:*}"
            sec_default="${sec_pair#*:}"
            if ! grep -q "$sec_name" "$fvs_final" 2>/dev/null; then
                printf '\n%s\n{\n    %s\n}\n' "$sec_name" "$sec_default" >> "$fvs_final"
            fi
        done

        # 6. ddt scheme case-sensitivity fix (sed fallback if Python fixer crashed)
        sed -i '/ddtSchemes/,/}/{s/\beuler\b/Euler/;}' "$fvs_final"
        sed -i '/ddtSchemes/,/}/{s/\bcranknicolson\b/CrankNicolson/I;}' "$fvs_final"
        sed -i '/ddtSchemes/,/}/{s/\bsteadystate\b/steadyState/I;}' "$fvs_final"
        sed -i '/ddtSchemes/,/}/{s/\blocaleuler\b/localEuler/I;}' "$fvs_final"

        # 7. Remove stray }; patterns (semicolons after closing braces cause parse errors)
        sed -i 's/}[[:space:]]*;/}/g' "$fvs_final"

        # 8. Remove hallucinated non-standard top-level blocks (sed fallback)
        # The Python fixer in Stage 3d2 already tries this, but as a safety net:
        # This removes short section-like names not in the valid set by simple grep+sed

        # 9. Fix MULES() wrapper: MULES(scheme) -> scheme
        sed -i -E 's/MULES\(([^)]*)\)/\1/g' "$fvs_final"
        # Bare MULES; without parens
        sed -i '/snGradSchemes/,/}/{s/MULES[[:space:]]*;/corrected;/;}' "$fvs_final"

        # 10. Fix fabricated scheme names
        sed -i 's/noLimitedConvection/Gauss linear/g' "$fvs_final"

        # 11. Fix laplacianSchemes: bare 'Gauss linear;' needs snGrad part
        sed -i '/laplacianSchemes/,/}/{s/Gauss linear[[:space:]]*;/Gauss linear corrected;/;}' "$fvs_final"

        # 12. Fix invalid snGrad scheme names (interpolation schemes used as snGrad)
        sed -i '/snGradSchemes/,/}/{s/\blimitedLinear\b[[:space:]]*[0-9.]*/corrected/;}' "$fvs_final"
        sed -i '/snGradSchemes/,/}/{s/\blinearUpwind\b/corrected/;}' "$fvs_final"
        sed -i '/snGradSchemes/,/}/{s/\bupwind\b/corrected/;}' "$fvs_final"
        sed -i '/snGradSchemes/,/}/{s/\bvanLeer\b/corrected/;}' "$fvs_final"

        # 13. Fix 'Gauss limitedLinear [N]' in gradSchemes -> cellLimited Gauss linear 1
        # (After bounded removal, 'bounded Gauss limitedLinear 1' becomes 'Gauss limitedLinear 1')
        sed -i '/gradSchemes/,/}/{s/Gauss limitedLinear[[:space:]]*[0-9.]*/cellLimited Gauss linear 1/;}' "$fvs_final"
    fi

    # Stage 3g: Final stray number sweep for fvSolution
    fvsol_final="${work_dir}/system/fvSolution"
    if [ -f "$fvsol_final" ]; then
        sed -i -E '/^[[:space:]]*[0-9]+\.?[0-9]*[[:space:]]*;?[[:space:]]*$/d' "$fvsol_final"
        # Remove stray }; patterns in fvSolution too
        sed -i 's/}[[:space:]]*;/}/g' "$fvsol_final"

        # Fix MULES() wrapper in fvSolution too
        sed -i -E 's/MULES\(([^)]*)\)/\1/g' "$fvsol_final"

        # Remove non-standard top-level blocks from fvSolution
        # (dimensionedScalar, boundaryConditions, meshSettings, turbulenceProperties, etc.)
        python3 -c "
import sys, re
path = sys.argv[1]
with open(path) as f:
    text = f.read()
valid_sections = {'FoamFile', 'solvers', 'PIMPLE', 'SIMPLE', 'PISO',
    'relaxationFactors', 'fieldBounds', 'cache', 'potentialFlow',
    'oversetInterpolation', 'oversetInterpolationRequired', 'residualControl'}
# Also allow certain flat keywords at top level
valid_flat = {'nNonOrthogonalCorrectors', 'nCorrectors', 'nOuterCorrectors',
    'momentumPredictor', 'consistent', 'pRefCell', 'pRefValue',
    'correctPhi', 'checkMeshCourantNo'}
lines = text.split('\\n')
output = []
depth = 0
skip_block = False
skip_depth = 0
i = 0
while i < len(lines):
    line = lines[i]
    s = line.strip()
    line_opens = s.count('{')
    line_closes = s.count('}')
    if skip_block:
        skip_depth += line_opens - line_closes
        if skip_depth <= 0:
            skip_block = False
        i += 1
        continue
    if depth == 0 and s and not s.startswith('{') and not s.startswith('}') and not s.startswith('//'):
        m = re.match(r'^(\\w+)', s)
        if m:
            kw = m.group(1)
            if kw not in valid_sections and kw not in valid_flat:
                if '{' in s:
                    skip_block = True
                    skip_depth = line_opens - line_closes
                    if skip_depth <= 0:
                        skip_block = False
                    i += 1
                    continue
                else:
                    j = i + 1
                    while j < len(lines) and not lines[j].strip():
                        j += 1
                    if j < len(lines) and lines[j].strip().startswith('{'):
                        skip_block = True
                        skip_depth = 0
                        i += 1
                        continue
                    elif kw not in valid_flat:
                        i += 1
                        continue
    depth += line_opens - line_closes
    if depth < 0:
        depth = 0
    output.append(line)
    i += 1
with open(path, 'w') as f:
    f.write('\\n'.join(output))
" "$fvsol_final" 2>>"$debug_log" || true

        # Ensure PIMPLE/SIMPLE/PISO algorithm section exists (check actual dict, not just word)
        if ! grep -qE '^[[:space:]]*(PIMPLE|SIMPLE|PISO)[[:space:]]*' "$fvsol_final" 2>/dev/null; then
            printf '\nPIMPLE\n{\n    nOuterCorrectors    1;\n    nCorrectors         2;\n    nNonOrthogonalCorrectors 1;\n}\n' >> "$fvsol_final"
        fi

        # Safety net: if fvSolution has no solvers keyword, replace with defaults
        if ! grep -q 'solvers' "$fvsol_final" 2>/dev/null; then
            _rb_replaced_fvsol=true
            cat > "$fvsol_final" << 'DEFAULT_FVSOL_EOF'
FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    object      fvSolution;
}
solvers
{
    "p.*" { solver PCG; preconditioner DIC; tolerance 1e-06; relTol 0.01; }
    "U.*" { solver PBiCGStab; preconditioner DILU; tolerance 1e-06; relTol 0.01; }
    "(k|epsilon|omega|nuTilda).*" { solver PBiCGStab; preconditioner DILU; tolerance 1e-06; relTol 0.01; }
    "(T|h|e|rho).*" { solver PBiCGStab; preconditioner DILU; tolerance 1e-06; relTol 0.01; }
    "alpha.*" { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-08; relTol 0; }
}
PIMPLE
{
    nOuterCorrectors    1;
    nCorrectors         2;
    nNonOrthogonalCorrectors 1;
}
relaxationFactors
{
    equations { ".*" 0.7; }
}
DEFAULT_FVSOL_EOF
        fi
    fi

    # Safety net for fvSchemes: if no standard sections, replace with defaults
    if [ -f "$fvs_final" ]; then
        if ! grep -qE 'ddtSchemes|gradSchemes|divSchemes' "$fvs_final" 2>/dev/null; then
            _rb_replaced_fvs=true
            cat > "$fvs_final" << 'DEFAULT_FVS_EOF'
FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    object      fvSchemes;
}
ddtSchemes { default Euler; }
gradSchemes { default Gauss linear; }
divSchemes { default Gauss linear; }
laplacianSchemes { default Gauss linear corrected; }
interpolationSchemes { default linear; }
snGradSchemes { default corrected; }
DEFAULT_FVS_EOF
        fi
    fi

    # Stage 3h: Dump file contents to debug log for post-mortem analysis
    if [ -n "$debug_log" ]; then
        echo "=== controlDict FINAL ($(basename $case_dir)) ===" >> "$debug_log" 2>/dev/null
        cat "${work_dir}/system/controlDict" >> "$debug_log" 2>/dev/null
        echo "=== fvSchemes FINAL ($(basename $case_dir)) ===" >> "$debug_log" 2>/dev/null
        cat "$fvs_final" >> "$debug_log" 2>/dev/null
        echo "=== fvSolution FINAL ($(basename $case_dir)) ===" >> "$debug_log" 2>/dev/null
        cat "$fvsol_final" >> "$debug_log" 2>/dev/null
        echo "=== END ==="  >> "$debug_log" 2>/dev/null
    fi

    # Repair-burden: check if content-repair stages changed anything
    _rb_fvs_post_content=$(md5sum "${work_dir}/system/fvSchemes" 2>/dev/null | cut -d' ' -f1 || echo "none")
    _rb_fvsol_post_content=$(md5sum "${work_dir}/system/fvSolution" 2>/dev/null | cut -d' ' -f1 || echo "none")
    [ "$_rb_fvs_pre_content" != "$_rb_fvs_post_content" ] && _rb_content_fvs=true
    [ "$_rb_fvsol_pre_content" != "$_rb_fvsol_post_content" ] && _rb_content_fvsol=true

    fi  # end MODE=repair content-repair stages (3d2–3h)

    # Stage 4: Run the solver
    solver_log="${work_dir}/log.${app}"
    solver_exit=0
    if [ $USE_FOAMRUN -eq 1 ]; then
        # OpenFOAM Foundation 11+: foamRun reads 'solver' keyword from controlDict
        # (injected in Stage 1b above).  No -solver CLI flag needed.
        # Run in subshell to suppress bash signal-trap messages (FPE/Abort)
        (timeout "$TIMEOUT" foamRun -case "$work_dir" > "$solver_log" 2>&1) 2>/dev/null || solver_exit=$?
    else
        # OpenFOAM ESI: call solver binary directly
        (timeout "$TIMEOUT" "$app" -case "$work_dir" > "$solver_log" 2>&1) 2>/dev/null || solver_exit=$?
    fi

    # Analyze the log
    init_ok=0
    steps_ok=0
    convergence="unknown"
    n_steps_run=0

    if [ -f "$solver_log" ]; then
        # Check if solver at least initialized (got past setup)
        if grep -q "^Time = " "$solver_log" 2>/dev/null; then
            init_ok=1
            n_init_ok=$((n_init_ok + 1))
        fi

        # Count time steps completed
        n_steps_run=$(grep -c "^Time = " "$solver_log" 2>/dev/null) || n_steps_run=0

        if [ "$n_steps_run" -gt 0 ]; then
            steps_ok=1
            n_steps_ok=$((n_steps_ok + 1))
        fi

        # Check convergence / completion
        if grep -q "^End$" "$solver_log" 2>/dev/null; then
            convergence="completed"
        elif grep -q "FOAM FATAL" "$solver_log" 2>/dev/null; then
            convergence="fatal_error"
        elif grep -qi "diverging\|unbounded" "$solver_log" 2>/dev/null; then
            convergence="diverged"
        elif [ $solver_exit -eq 124 ]; then
            convergence="timeout"
        elif [ $solver_exit -eq 136 ] || [ $solver_exit -eq 134 ]; then
            # 136 = SIGFPE (128+8), 134 = SIGABRT (128+6)
            convergence="signal_crash"
        fi
    fi

    # Save solver log next to original case
    cp "$solver_log" "${case_dir}/log.${app}" 2>/dev/null || true
    cp "$mesh_log" "${case_dir}/log.blockMesh" 2>/dev/null || true
    # Save debug fixer log and patched files for post-mortem
    cp "$debug_log" "${case_dir}/debug_fixers.log" 2>/dev/null || true
    cp "${work_dir}/system/controlDict" "${case_dir}/system/controlDict.patched" 2>/dev/null || true
    cp "${work_dir}/system/fvSchemes" "${case_dir}/system/fvSchemes.patched" 2>/dev/null || true
    cp "${work_dir}/system/fvSolution" "${case_dir}/system/fvSolution.patched" 2>/dev/null || true

    # Report
    if [ $steps_ok -eq 1 ]; then
        echo "RUN_OK (${n_steps_run} steps, ${convergence})"
    elif [ $init_ok -eq 1 ]; then
        echo "INIT_OK but 0 steps (${convergence})"
    else
        echo "INIT_FAIL (${convergence})"
    fi

    python3 -c "
import json, sys, re
log_tail = ''
fatal_msg = ''
try:
    text = open(sys.argv[8]).read()
    # Extract the actual FOAM FATAL error block
    m = re.search(r'--> FOAM FATAL.*?(?=\n\n|FOAM exiting|$)', text, re.DOTALL)
    if m:
        fatal_msg = m.group().strip()[:800]
    # Also keep last 20 lines for context
    lines = text.strip().split('\n')
    log_tail = '|'.join(l.rstrip() for l in lines[-20:])[:1500]
except: pass
rec = {
    'case': sys.argv[1],
    'application': sys.argv[2],
    'stage': 'run',
    'mesh_ok': True,
    'init_ok': sys.argv[3] == '1',
    'steps_ok': sys.argv[4] == '1',
    'steps_completed': int(sys.argv[5]),
    'convergence': sys.argv[6],
    'solver_exit': int(sys.argv[7]),
    'log_tail': log_tail,
    'fatal_msg': fatal_msg,
    'repair_burden': {
        'brace_repair': sys.argv[9] == 'true',
        'compat_fvschemes': sys.argv[10] == 'true',
        'compat_fvsolution': sys.argv[11] == 'true',
        'content_fvschemes': sys.argv[12] == 'true',
        'content_fvsolution': sys.argv[13] == 'true',
        'replaced_fvschemes': sys.argv[14] == 'true',
        'replaced_fvsolution': sys.argv[15] == 'true',
    }
}
print(json.dumps(rec))
" "$case_name" "$app" "$init_ok" "$steps_ok" "$n_steps_run" "$convergence" "$solver_exit" "$solver_log" \
  "$_rb_brace" "$_rb_compat_fvs" "$_rb_compat_fvsol" "$_rb_content_fvs" "$_rb_content_fvsol" "$_rb_replaced_fvs" "$_rb_replaced_fvsol" >> "$TMPJSONL"

    rm -rf "$work_dir"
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
echo "  Tier 2: Solver Execution Summary (${MODE})"
echo "============================================"
echo "  Total processed: ${n_processed}"
echo "  Mesh OK:         ${n_mesh_ok}"
echo "  Solver init OK:  ${n_init_ok}"
echo "  Solver steps OK: ${n_steps_ok}"
echo "  Results: ${RESULTS_FILE}"
echo ""
