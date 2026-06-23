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
