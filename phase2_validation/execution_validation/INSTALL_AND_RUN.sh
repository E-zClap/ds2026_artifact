#!/bin/bash
# ============================================================================
# PACD Execution Validation — Full Setup & Run Guide
# ============================================================================
# Everything runs from: ~/okiro/phase2_validation/execution_validation/
# Total disk usage is ~130 MB — fits comfortably in any home directory.
# ============================================================================

BASEDIR="$HOME/okiro"
EXECDIR="${BASEDIR}/phase2_validation/execution_validation"

# =============================================
# STEP 0: One-time setup (run once)
# =============================================

# Load OpenFOAM
module load openfoam/11.0

# Install Python dependencies
pip install --user numpy scipy

# =============================================
# STEP 1: Transfer files from Windows
# =============================================

# FROM YOUR WINDOWS MACHINE (PowerShell or Git Bash):
# scp -r C:\Users\musta\Documents\trn\QSing\okiro\phase1_code un6797@<host>:~/okiro/
# scp -r C:\Users\musta\Documents\trn\QSing\okiro\phase2_validation un6797@<host>:~/okiro/

# Or tar + scp (faster for many small files):
# cd C:\Users\musta\Documents\trn\QSing\okiro
# tar czf okiro_data.tar.gz phase1_code phase2_validation
# scp okiro_data.tar.gz un6797@<host>:~/okiro/
# Then on the HPC:
# cd ~/okiro && tar xzf okiro_data.tar.gz

# =============================================
# STEP 2: Fix line endings (Windows -> Unix)
# =============================================
cd "$EXECDIR"

# Fix all shell scripts
for f in *.sh; do
    sed -i 's/\r$//' "$f"
done

# Fix all Python scripts
find "${BASEDIR}/phase2_validation" -name "*.py" -exec sed -i 's/\r$//' {} \;

# Fix OpenFOAM dictionary files (they must not have \r)
find "${EXECDIR}/execution_cases" -type f -exec sed -i 's/\r$//' {} \;

# Make scripts executable
chmod +x *.sh

# =============================================
# STEP 3: Verify OpenFOAM
# =============================================
module load openfoam/11.0

which foamDictionary
which foamRun      # OF 11 Foundation uses foamRun instead of individual solvers
which blockMesh
echo "OpenFOAM version: $(foamDictionary -help 2>&1 | head -1 || echo unknown)"

# =============================================
# STEP 4: Run Tier 1 (foamDictionary validation)
# =============================================
cd "$EXECDIR"

bash foam_validate.sh execution_cases

# ~1-2 minutes for ~44 cases (scales linearly with case count)
# Output: foam_validate_results.json

# =============================================
# STEP 5: Run Tier 2 (real solver execution)
# =============================================

# Protocol A: Raw execution (no sanitizer/repair — tests raw LLM output)
bash foam_run.sh --cases-dir execution_cases --timeout 300 --mode raw
# Output: foam_run_results_raw.json

# Protocol B: Compat-only execution (OF11 schema fixes only)
bash foam_run.sh --cases-dir execution_cases --timeout 300 --mode compat
# Output: foam_run_results_compat.json

# Protocol C: Repair-harness execution (full sanitizer + fixers)
bash foam_run.sh --cases-dir execution_cases --timeout 300 --mode repair
# Output: foam_run_results.json

# Or use batch job (recommended — see STEP 6)

# =============================================
# STEP 6: Batch job submission
# =============================================

cat > "${EXECDIR}/run_foam_job.sh" << 'JOBEOF'
#!/bin/bash
#$ -l rt_C.small=1
#$ -l h_rt=2:00:00
#$ -j y
#$ -cwd
#$ -N pacd_foam

# For SLURM:
#SBATCH --job-name=pacd_foam
#SBATCH --time=02:00:00
#SBATCH --nodes=1
#SBATCH --ntasks=1

# For PBS:
#PBS -N pacd_foam
#PBS -l walltime=02:00:00
#PBS -l nodes=1:ppn=1
#PBS -j oe

module load openfoam/11.0
module load python 2>/dev/null || true

EXECDIR="$HOME/okiro/phase2_validation/execution_validation"
cd "$EXECDIR"

echo "=== Starting PACD Execution Validation ==="
echo "Date: $(date)"
echo "Host: $(hostname)"
echo ""

# Tier 1: foamDictionary validation
echo ">>> Tier 1: foamDictionary validation..."
bash foam_validate.sh execution_cases
echo ""

# Tier 2A: Raw execution (no sanitizer/repair)
echo ">>> Tier 2A: Raw solver execution..."
bash foam_run.sh --cases-dir execution_cases --timeout 300 --mode raw
echo ""

# Tier 2B: Compat-only execution (OF11 schema fixes only)
echo ">>> Tier 2B: Compat-only solver execution..."
bash foam_run.sh --cases-dir execution_cases --timeout 300 --mode compat
echo ""

# Tier 2C: Repair-harness execution
echo ">>> Tier 2C: Repair-harness solver execution..."
bash foam_run.sh --cases-dir execution_cases --timeout 300 --mode repair
echo ""

# Analysis
echo ">>> Analyzing results..."
python3 analyze_foam_results.py
echo ""

echo "=== Done: $(date) ==="
JOBEOF

chmod +x "${EXECDIR}/run_foam_job.sh"

# Submit (pick your scheduler):
# SLURM:   sbatch run_foam_job.sh
# PBS:     qsub run_foam_job.sh
# SGE:     qsub run_foam_job.sh

# =============================================
# STEP 7: Check results
# =============================================

ls -la foam_validate_results.json     # Tier 1
ls -la foam_run_results_raw.json      # Tier 2A (raw)
ls -la foam_run_results.json          # Tier 2B (repair)

python3 analyze_foam_results.py

# =============================================
# STEP 8: Copy results back to Windows
# =============================================

# On the HPC:
# cd ~/okiro/phase2_validation/execution_validation
# tar czf foam_results.tar.gz foam_validate_results.json foam_run_results_raw.json foam_run_results.json

# On Windows:
# scp un6797@<host>:~/okiro/phase2_validation/execution_validation/foam_results.tar.gz .


# =============================================================================
# APPENDIX: Install OpenFOAM manually (if no module available)
# =============================================================================
# Only needed if `module avail` shows no OpenFOAM.
#
# Option A: Spack (if available on your system)
#   spack install openfoam@2312
#   spack load openfoam@2312
#
# Option B: Singularity/Apptainer container
#   singularity pull openfoam.sif docker://openfoam/openfoam:2312
#   singularity exec openfoam.sif bash foam_validate.sh execution_cases
#   singularity exec openfoam.sif bash foam_run.sh --cases-dir execution_cases
#
# Option C: Build from source
#   wget -q https://dl.openfoam.com/source/v2312/OpenFOAM-v2312.tgz
#   tar xzf OpenFOAM-v2312.tgz && cd OpenFOAM-v2312
#   source etc/bashrc
#   ./Allwmake -j 8 -q
# =============================================================================
