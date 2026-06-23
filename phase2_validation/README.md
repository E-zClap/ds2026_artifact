# Phase 2 — Publishable Validation

This directory contains scripts for turning the Phase 1 benchmark results into publishable evidence.

## Status

Phase 1 results (frozen):
- **ZS PACD α=0.50**: 60.5% structural, +15.8pp, 36W/1T/9L
- **ZS PACD α=0.70**: 29.9% physics, +22.2pp
- **FS Fine α=0.08**: 74.7% physics, +1.1pp, 19W/11T/16L

## Directory Structure

```
phase2_validation/
├── README.md                         ← this file
├── config.py                         ← shared paths, frozen alphas, solver families
├── split_dev_test.py                 ← step 1: stratified dev/test split
├── bootstrap_significance.py         ← step 2: CIs + paired tests
├── solver_family_analysis.py         ← step 3: formal grouping experiment
├── splits/                           ← output of split_dev_test.py
│   ├── dev.jsonl
│   ├── test.jsonl
│   └── split_report.txt
└── execution_validation/             ← step 4: OpenFOAM execution
    ├── select_subset.py              ← pick ~15 prompts for execution
    ├── extract_cases.py              ← build case directories from results
    ├── run_and_check.py              ← run OpenFOAM + collect metrics
    ├── execution_subset.jsonl        ← output of select_subset.py
    ├── execution_cases/              ← output of extract_cases.py
    └── execution_results.json        ← output of run_and_check.py
```

## Execution Order

### Step 1: Dev/Test Split
```bash
cd phase2_validation
python split_dev_test.py
```
Creates `splits/dev.jsonl` and `splits/test.jsonl`. The split is deterministic (seed=42), stratified by difficulty tier. Alpha was selected on all 46 prompts; the test set provides a held-out evaluation to report in the paper.

### Step 2: Re-evaluate on Test Set Only
Re-run the Phase 1 evaluators restricted to test-set prompts. Existing evaluation.json files contain all prompts — the significance scripts filter by split internally.

### Step 3: Bootstrap Significance
```bash
# All prompts (sanity check)
python bootstrap_significance.py

# Test set only (paper-reportable)
python bootstrap_significance.py --split test
```
Reports:
- 95% bootstrap CI on mean score delta
- Wilcoxon signed-rank p-value
- Cohen's d effect size
- Per solver-family breakdown

### Step 4: Solver-Family Heterogeneity
```bash
# V1 structural
python solver_family_analysis.py --evaluator v1

# V2 physics
python solver_family_analysis.py --evaluator v2 --metric physics

# Test set only
python solver_family_analysis.py --split test --evaluator v1
```
Tests the hypothesis that PACD benefit varies by solver family, using Kruskal-Wallis across groups and Mann-Whitney for buoyancy/compressible vs density-based/exotic.

### Step 5: Execution Validation
```bash
cd execution_validation

# Select ~15 prompts from the test split
python select_subset.py --from-split test --n 15

# Extract generated system files into case directories
python extract_cases.py

# Dry run (parse check only, no OpenFOAM needed)
python run_and_check.py --dry-run

# Full run (requires OpenFOAM installation or Docker)
python run_and_check.py --docker openfoam/openfoam:2312
```

**Note:** Execution validation requires completing each case with:
- `system/blockMeshDict` (mesh definition for the geometry)
- `0/` boundary conditions (solver- and case-specific)
- `constant/` physical properties

The extract script provides templates, but case-specific files must be authored per prompt. Start with the simplest cases (icoFoam cavity, simpleFoam backstep) and work outward.

## Frozen Configurations

| Regime | Alpha | Rationale |
|--------|-------|-----------|
| ZS structural | 0.50 | Peak v1 score (60.5%), 36W/1T/9L |
| ZS physics | 0.70 | Peak v2 physics (29.9%) |
| FS (Fine) | 0.08 | Best physics (74.7%), only positive W/L balance |

No further alpha tuning on the 46-prompt benchmark.

## Solver Family Groupings

| Family | Solvers | PACD Effect (FS physics) |
|--------|---------|--------------------------|
| common | simpleFoam, pimpleFoam, icoFoam, pisoFoam | Neutral to mild negative |
| buoyancy_compressible | buoyantPimple, buoyantBoussinesq, rhoSimple, rhoPimple | Positive (+1.7 to +12.9pp) |
| density_exotic | rhoCentral, sonicFoam, compressibleInter, interPhaseChange | Negative (-8 to -20pp) |
| multiphase | interFoam | Mild positive (+2.9pp) |

## Future Extensions (after fixed-alpha paper)

1. **Adaptive alpha**: Per solver-family or per-entropy alpha schedule
2. **Task-corrupted amateur**: Test whether it recovers density-based/acoustic families
3. **Additional prompts**: New held-out prompts for broader generalization claims
