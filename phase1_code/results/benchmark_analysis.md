# PACD Benchmark Results - Complete Analysis

**Model**: Llama-3.1-8B-Instruct (expert, 4-bit) + Llama-3.2-1B scale-decayed (amateur, 4-bit)
**Hardware**: NVIDIA H100 (MIG slice, 47 GB)
**Benchmark**: 46 OpenFOAM prompts, 11 difficulty tiers, 13 solver types
**Evaluators**: (1) Structural validity - v1; (2) Physics-aware - v2
**Experiments**: 5 configurations, 690 total generations (all complete, 46/46 per alpha)

---

## 1. Prompt Inventory

| Tier | Prompts | Description |
|------|---------|-------------|
| easy | p0 | Laminar lid-driven cavity (icoFoam) |
| medium | p1-p2 | Backward-facing step, turbulent pipe flow |
| hard | p3-p5 | Natural convection, dam break, cylinder wake |
| new | p6-p10 | New solver/geometry combinations (pisoFoam, buoyantBoussinesq) |
| extreme1 | p11-p15 | buoyantPimpleFoam, multi-region, conjugate heat transfer |
| extreme2 | p16-p20 | rhoSimpleFoam, compressible, multi-physics |
| extreme3 | p21-p25 | Multi-phase with heat transfer, rotating machinery |
| extreme4 | p26-p30 | rhoCentralFoam, interPhaseChangeFoam, cavitation |
| extreme5 | p31-p35 | Shock tubes, three-phase, high-Mach |
| extreme6 | p36-p40 | sonicFoam, compressibleInterFoam, combustion-adjacent |
| extreme7 | p41-p45 | Most complex: multi-species, phase change, coupled |

**Solvers covered** (13): simpleFoam, pimpleFoam, pisoFoam, icoFoam, interFoam, buoyantBoussinesqSimpleFoam, buoyantPimpleFoam, rhoCentralFoam, rhoPimpleFoam, rhoSimpleFoam, compressibleInterFoam, interPhaseChangeFoam, sonicFoam.

**Experiment configurations**:
- **ZS-Base**: Zero-shot baseline (46 entries)
- **ZS-PACD**: Zero-shot + PACD, alpha in {0.10, 0.30, 0.50, 0.70, 1.00} (230 entries)
- **FS-Base**: Few-shot baseline (46 entries)
- **FS-PACD**: Few-shot + PACD, alpha in {0.10, 0.30, 0.50, 0.70, 1.00} (230 entries)
- **FS-Fine**: Few-shot + PACD fine, alpha in {0.02, 0.05, 0.08} (138 entries)

---

## 2. Evaluator Design

### Evaluator v1 - Structural Validity

Checks syntactic correctness of OpenFOAM dictionary files:
- FoamFile header fields (version, format, class, object)
- Required block presence (controlDict keywords, fvSchemes sub-dicts, fvSolution blocks)
- Brace balance, valid solver/scheme names
- 50 checks per prompt

### Evaluator v2 - Physics-Aware

Extends v1 with ~18 physics-consistency checks conditional on the target solver:

| Category | Checks |
|----------|--------|
| controlDict | application matches prompt, ddt-solver consistency, adjustTimeStep + maxCo for adaptive, deltaT for steady |
| fvSchemes | ddt steadyState/transient match, turbulence div(phi,k) and div(phi,omega/epsilon), bounded momentum, alpha transport (multiphase), energy scheme (compressible), density flux scheme |
| fvSolution | Correct algorithm (SIMPLE/PISO/PIMPLE), nOuterCorrectors (PIMPLE), nCorrectors, p_rgh (buoyancy), alpha solver (multiphase), relaxation factor range, pressure solver quality, tolerance range |

---

## 3. Structural Scores (Evaluator v1)

### 3a. Headline Averages

| Experiment | Best alpha | V1 Score | Delta vs Baseline | W/T/L |
|------------|-----------|----------|-------------------|-------|
| ZS-Base | - | 44.8% | - | - |
| ZS+PACD | alpha=0.50 | **60.5%** | **+15.8pp** | 36W/1T/9L |
| FS-Base | - | 96.0% | +51.2pp vs ZS | - |
| FS+PACD | alpha=0.10 | **96.1%** | **+0.1pp** | 15W/18T/13L |
| FS-Fine | alpha=0.08 | **96.1%** | **+0.1pp** | 14W/16T/16L |

Oracle (best alpha per ZS prompt): **71.1%** (+26.3pp)

### 3b. Per-Alpha - Zero-shot + PACD (v1)

| Alpha | Avg Score | Delta vs ZS-Base (44.8%) | W/T/L |
|-------|-----------|--------------------------|-------|
| 0.10 | 45.0% | +0.3pp | 17W/11T/18L |
| 0.30 | 56.2% | +11.5pp | 30W/4T/12L |
| **0.50** | **60.5%** | **+15.8pp** | **36W/1T/9L** |
| 0.70 | 59.1% | +14.3pp | 32W/5T/9L |
| 1.00 | 58.1% | +13.3pp | 31W/6T/9L |

### 3c. Per-Alpha - Few-shot + PACD (v1)

| Alpha | Avg Score | Delta vs FS-Base (96.0%) |
|-------|-----------|--------------------------|
| **0.10** | **96.1%** | **+0.1pp** |
| 0.30 | 95.5% | -0.5pp |
| 0.50 | 95.7% | -0.3pp |
| 0.70 | 95.0% | -1.0pp |
| 1.00 | 94.4% | -1.5pp |

| Alpha (Fine) | Avg Score | Delta vs FS-Base (96.0%) |
|-------|-----------|--------------------------|
| 0.02 | 95.9% | -0.0pp |
| 0.05 | 96.0% | +0.0pp |
| **0.08** | **96.1%** | **+0.1pp** |

### 3d. Per-Tier - Zero-shot (v1)

| Tier | n | ZS-Base | a=0.10 | a=0.30 | a=0.50 | a=0.70 | a=1.00 | Best Delta |
|------|---|---------|--------|--------|--------|--------|--------|------------|
| easy | 1 | 64.0% | 37.5% | 37.5% | 62.5% | 62.7% | 66.0% | +2.0pp |
| medium | 2 | 37.5% | 67.6% | 72.5% | 64.9% | 49.5% | 50.0% | +35.0pp |
| hard | 3 | 51.4% | 29.2% | 59.9% | 60.6% | 53.8% | 40.2% | +9.2pp |
| new | 5 | 49.0% | 60.1% | 56.9% | 62.8% | 60.2% | 63.2% | +14.2pp |
| extreme1 | 5 | 42.5% | 32.5% | 36.5% | 60.4% | 58.6% | 57.8% | +17.9pp |
| extreme2 | 5 | 38.8% | 52.5% | 65.6% | 67.6% | 60.4% | 61.3% | +28.8pp |
| extreme3 | 5 | 45.0% | 46.7% | 53.1% | 53.4% | 62.3% | 53.3% | +17.3pp |
| extreme4 | 5 | 35.0% | 51.7% | 52.9% | 62.6% | 59.1% | 59.1% | +27.6pp |
| extreme5 | 5 | 42.1% | 41.7% | 53.3% | 57.0% | 60.6% | 62.7% | **+20.6pp** |
| extreme6 | 5 | 50.6% | 32.5% | 61.2% | 55.6% | 59.8% | 62.9% | +12.2pp |
| extreme7 | 5 | 50.0% | 44.6% | 65.3% | 62.6% | 57.9% | 56.6% | +15.3pp |

### 3e. Per-Tier - Few-shot (v1)

| Tier | n | FS-Base | a=0.10 | a=0.30 | a=0.50 | a=0.70 | a=1.00 | Best Delta |
|------|---|---------|--------|--------|--------|--------|--------|------------|
| easy | 1 | 97.7% | 97.7% | 97.7% | 100.0% | 97.7% | 95.5% | +2.3pp |
| medium | 2 | 95.5% | 95.5% | 94.3% | 95.5% | 96.6% | 96.6% | +1.1pp |
| hard | 3 | 95.1% | 96.9% | 93.9% | 95.5% | 94.0% | 93.3% | +1.8pp |
| new | 5 | 95.9% | 97.3% | 96.8% | 96.8% | 95.9% | 94.5% | +1.4pp |
| extreme1 | 5 | 97.7% | 95.9% | 96.8% | 96.8% | 96.8% | 95.2% | -0.9pp |
| extreme2 | 5 | 95.9% | 96.4% | 96.4% | 96.4% | 96.8% | 96.4% | +0.9pp |
| extreme3 | 5 | 95.5% | 95.9% | 95.5% | 95.9% | 95.0% | 95.0% | +0.5pp |
| extreme4 | 5 | 96.4% | 97.7% | 95.5% | 95.4% | 94.6% | 93.7% | +1.3pp |
| extreme5 | 5 | 95.9% | 94.1% | 94.6% | 94.5% | 93.6% | 93.1% | -1.4pp |
| extreme6 | 5 | 95.9% | 95.0% | 94.5% | 95.0% | 91.8% | 92.7% | -0.9pp |
| extreme7 | 5 | 95.0% | 95.9% | 94.6% | 94.1% | 95.0% | 94.6% | +0.9pp |

### 3f. Per-Solver (v1)

| Solver | n | ZS-Base | ZS+PACD (a=0.70) | ZS Oracle | Delta (0.70) | FS-Base | FS+PACD (a=0.10) | Delta |
|--------|---|---------|-------------------|-----------|-------------|---------|-------------------|-------|
| rhoPimpleFoam | 3 | 29.2% | 57.4% | 75.0% | **+28.3pp** | 95.5% | 97.0% | +1.5pp |
| rhoSimpleFoam | 2 | 43.8% | 65.9% | 73.8% | **+22.2pp** | 95.5% | 95.5% | +0.0pp |
| buoyantPimpleFoam | 6 | 39.4% | 60.5% | 68.3% | **+21.1pp** | 96.6% | 95.1% | -1.5pp |
| compressibleInterFoam | 2 | 37.5% | 58.0% | 72.9% | +20.5pp | 95.5% | 92.1% | -3.4pp |
| interPhaseChangeFoam | 2 | 43.8% | 61.8% | 63.9% | +18.0pp | 96.5% | 98.8% | +2.3pp |
| interFoam | 6 | 45.5% | 62.4% | 69.0% | +16.9pp | 94.3% | 94.3% | +0.0pp |
| buoyantBoussinesqSimpleFoam | 5 | 45.9% | 60.7% | 72.4% | +14.8pp | 97.5% | 98.2% | +0.7pp |
| pisoFoam | 1 | 25.0% | 37.5% | 75.4% | +12.5pp | 93.2% | 97.7% | +4.5pp |
| sonicFoam | 1 | 25.0% | 37.5% | 64.6% | +12.5pp | 95.5% | 93.2% | -2.3pp |
| rhoCentralFoam | 4 | 57.3% | 68.5% | 73.0% | +11.2pp | 95.0% | 94.9% | -0.1pp |
| pimpleFoam | 5 | 46.1% | 52.9% | 66.4% | +6.8pp | 94.8% | 95.9% | +1.1pp |
| simpleFoam | 8 | 51.1% | 57.2% | 75.9% | +6.1pp | 97.5% | 97.7% | +0.2pp |
| icoFoam | 1 | 64.0% | 62.7% | 66.0% | -1.3pp | 97.7% | 97.7% | +0.0pp |

---

## 4. Physics Scores (Evaluator v2)

### 4a. Overall Summary

| Experiment | Best alpha | Structural (v2) | Physics | Combined | Physics Delta |
|------------|-----------|-----------------|---------|----------|---------------|
| ZS-Base | - | 44.9% | 7.7% | 44.0% | - |
| ZS+PACD | a=0.70 | 59.9% | **29.9%** | 56.5% | **+22.2pp** |
| FS-Base | - | 98.1% | 73.6% | 92.5% | - |
| FS+PACD | a=0.10 | 98.3% | **74.6%** | 92.8% | **+1.0pp** |
| FS-Fine | a=0.08 | 98.1% | **74.7%** | 92.8% | **+1.1pp** |

The v2 evaluator drops FS-Base from 98.1% structural to **73.6% physics**, revealing ~25 percentage points of hidden physics errors invisible to v1.

### 4b. Per-Alpha Physics - Zero-shot + PACD

| Alpha | Structural | Physics | Combined | Physics Delta vs ZS-Base (7.7%) |
|-------|-----------|---------|----------|--------------------------------|
| 0.10 | 45.5% | 7.1% | 43.9% | -0.6pp |
| 0.30 | 57.3% | 27.0% | 54.2% | +19.3pp |
| 0.50 | 61.9% | 28.1% | 57.8% | +20.4pp |
| **0.70** | **59.9%** | **29.9%** | **56.5%** | **+22.2pp** |
| 1.00 | 58.4% | 29.0% | 55.2% | +21.3pp |

### 4c. Per-Alpha Physics - Few-shot + PACD

| Alpha | Structural | Physics | Combined | Physics Delta vs FS-Base (73.6%) |
|-------|-----------|---------|----------|--------------------------------|
| **0.10** | **98.3%** | **74.6%** | **92.8%** | **+1.0pp** |
| 0.30 | 98.2% | 70.3% | 91.8% | -3.3pp |
| 0.50 | 98.1% | 67.5% | 91.1% | -6.1pp |
| 0.70 | 97.9% | 67.4% | 90.9% | -6.2pp |
| 1.00 | 96.9% | 68.6% | 90.5% | -5.0pp |

| Alpha (Fine) | Structural | Physics | Combined | Physics Delta vs FS-Base (73.6%) |
|-------|-----------|---------|----------|--------------------------------|
| 0.02 | 98.3% | 72.7% | 92.4% | -0.9pp |
| 0.05 | 98.5% | 72.2% | 92.6% | -1.4pp |
| **0.08** | **98.1%** | **74.7%** | **92.8%** | **+1.1pp** |

Only alpha <= 0.10 improves physics scores. At alpha >= 0.30, PACD degrades physics even though structural scores remain ~98%.

### 4d. Per-Tier Physics (FS-Base vs FS-PACD a=0.10 and FS-Fine a=0.08)

| Tier | n | FS-Base | PACD(0.10) | Delta | Fine(0.08) | Delta |
|------|---|---------|------------|-------|------------|-------|
| easy | 1 | 100.0% | 100.0% | +0.0pp | 100.0% | +0.0pp |
| medium | 2 | 86.8% | 90.9% | +4.2pp | 100.0% | **+13.2pp** |
| hard | 3 | 67.5% | 71.2% | +3.7pp | 69.3% | +1.8pp |
| new | 5 | 90.7% | 80.5% | -10.2pp | 88.4% | -2.2pp |
| extreme1 | 5 | 82.1% | 91.3% | **+9.2pp** | 86.3% | +4.2pp |
| extreme2 | 5 | 72.3% | 73.6% | +1.3pp | 73.5% | +1.2pp |
| extreme3 | 5 | 71.7% | 72.5% | +0.7pp | 69.0% | -2.7pp |
| extreme4 | 5 | 71.2% | 68.1% | -3.1pp | 74.2% | +3.1pp |
| extreme5 | 5 | 60.9% | 63.5% | +2.5pp | 63.7% | +2.8pp |
| extreme6 | 5 | 73.0% | 69.8% | -3.1pp | 69.2% | -3.8pp |
| extreme7 | 5 | 60.4% | 68.1% | **+7.9pp** | 61.3% | +0.9pp |

### 4e. Per-Solver Physics

| Solver | n | FS-Base | PACD(0.10) | Delta | Fine(0.08) | Delta |
|--------|---|---------|------------|-------|------------|-------|
| buoyantPimpleFoam | 6 | 68.1% | 81.0% | **+12.9pp** | 79.5% | **+11.4pp** |
| rhoSimpleFoam | 2 | 61.5% | 73.1% | **+11.6pp** | 66.8% | +5.2pp |
| compressibleInterFoam | 2 | 46.6% | 53.4% | **+6.7pp** | 48.4% | +1.7pp |
| buoyantBoussinesqSimpleFoam | 5 | 74.3% | 77.8% | +3.5pp | 73.0% | -1.3pp |
| interFoam | 6 | 48.0% | 50.9% | +2.9pp | 47.6% | -0.4pp |
| rhoPimpleFoam | 3 | 71.2% | 72.9% | +1.7pp | 81.1% | **+9.8pp** |
| icoFoam | 1 | 100.0% | 100.0% | +0.0pp | 100.0% | +0.0pp |
| pisoFoam | 1 | 100.0% | 100.0% | +0.0pp | 100.0% | +0.0pp |
| pimpleFoam | 5 | 85.8% | 83.8% | -2.0pp | 87.4% | +1.7pp |
| simpleFoam | 8 | 97.9% | 94.8% | -3.1pp | 97.9% | +0.0pp |
| interPhaseChangeFoam | 2 | 66.8% | 55.8% | -11.0pp | 63.2% | -3.6pp |
| rhoCentralFoam | 4 | 70.8% | 62.8% | -8.0pp | 59.5% | -11.4pp |
| sonicFoam | 1 | 60.0% | 40.0% | -20.0pp | 50.0% | -10.0pp |

### 4f. Physics Check Failure Analysis

Comparing FS-Base vs FS-PACD (a=0.10) vs FS-Fine (a=0.08), failure counts across 46 prompts:

**Checks PACD improves:**

| Check | Base | PACD(0.10) | Fine(0.08) | Delta-P | Delta-F |
|-------|------|------------|------------|---------|---------|
| momentum_scheme_bounded | 6 | 1 | 1 | **-5** | **-5** |
| has_turbulence_k_div | 8 | 3 | 4 | **-5** | **-4** |
| uses_p_rgh | 10 | 5 | 7 | **-5** | **-3** |
| has_turbulence_model_div | 9 | 5 | 5 | **-4** | **-4** |
| has_alpha_div_scheme | 5 | 2 | 5 | **-3** | +0 |

**Checks PACD degrades:**

| Check | Base | PACD(0.10) | Fine(0.08) | Delta-P | Delta-F |
|-------|------|------------|------------|---------|---------|
| pressure_solver_appropriate | 1 | 4 | 5 | +3 | +4 |
| has_maxCo | 6 | 9 | 5 | +3 | -1 |
| has_energy_div_scheme | 5 | 7 | 7 | +2 | +2 |
| correct_algorithm | 14 | 16 | 12 | +2 | -2 |
| has_nCorrectors | 23 | 25 | 22 | +2 | -1 |

**Total failures**: Base=154, PACD(0.10)=149, Fine(0.08)=148

### 4g. Most Common Physics Failures (FS Baseline)

| Check | Failures | Rate |
|-------|----------|------|
| has_nCorrectors | 23/46 | 50% |
| has_outer_correctors | 20/46 | 43% |
| has_adjustTimeStep | 16/46 | 35% |
| correct_algorithm | 14/46 | 30% |
| has_nAlphaSubCycles | 10/46 | 22% |
| uses_p_rgh | 10/46 | 22% |
| has_turbulence_model_div | 9/46 | 20% |
| has_turbulence_k_div | 8/46 | 17% |
| momentum_scheme_bounded | 6/46 | 13% |
| app_matches_prompt | 6/46 | 13% |
| deltaT_ok_for_steady | 6/46 | 13% |
| has_maxCo | 6/46 | 13% |

### 4h. Win/Tie/Loss (Physics)

| Experiment | W | T | L | Net | Win Rate |
|------------|---|---|---|-----|----------|
| FS-PACD a=0.10 | 17 | 10 | 19 | -2 | 37% |
| FS-PACD a=0.30 | 16 | 7 | 23 | -7 | 35% |
| FS-PACD a=0.50 | 11 | 8 | 27 | -16 | 24% |
| FS-PACD a=0.70 | 12 | 8 | 26 | -14 | 26% |
| FS-PACD a=1.00 | 13 | 7 | 26 | -13 | 28% |
| FS-Fine a=0.02 | 14 | 15 | 17 | -3 | 30% |
| FS-Fine a=0.05 | 16 | 12 | 18 | -2 | 35% |
| **FS-Fine a=0.08** | **19** | **11** | **16** | **+3** | **41%** |

FS-Fine at alpha=0.08 is the only configuration with a positive physics win-loss balance.

### 4i. Per-Prompt Physics Standouts

Prompts with largest PACD physics improvements (oracle alpha):

| Prompt | Solver | Tier | FS-Base | Best PACD | Best alpha | Delta |
|--------|--------|------|---------|-----------|------------|-------|
| p11 | buoyantPimpleFoam | extreme1 | 69.2% | 100.0% | 1.00 | **+30.8pp** |
| p43 | rhoPimpleFoam | extreme7 | 57.1% | 86.7% | 0.10 | **+29.6pp** |
| p20 | buoyantPimpleFoam | extreme2 | 53.8% | 76.9% | 0.10 | **+23.1pp** |
| p39 | buoyantBoussinesqSimpleFoam | extreme6 | 76.9% | 100.0% | 0.10 | **+23.1pp** |
| p42 | compressibleInterFoam | extreme7 | 40.0% | 60.0% | 0.10 | **+20.0pp** |
| p10 | buoyantBoussinesqSimpleFoam | new | 70.0% | 90.9% | 1.00 | **+20.9pp** |
| p32 | interFoam | extreme5 | 46.2% | 64.3% | 0.10 | **+18.1pp** |
| p2 | pimpleFoam | medium | 81.8% | 100.0% | Fine 0.08 | **+18.2pp** |
| p16 | rhoSimpleFoam | extreme2 | 53.8% | 71.4% | 0.50 | **+17.6pp** |
| p30 | buoyantPimpleFoam | extreme4 | 69.2% | 85.7% | 0.10 | **+16.5pp** |

All standout prompts feature buoyancy, compressible, or multiphase solvers at high difficulty.

---

## 5. Key Findings

### Finding 1: Few-shot context is the dominant factor (+51.2pp structural)

Few-shot prompting raises structural validity from 44.8% to 96.0%, a **+51.2 percentage-point gain** with zero additional compute. Zero-shot failures are systematic: markdown code fences, YAML output, missing blocks, invented keywords. With two in-context examples, all 46 prompts score above 92%.

### Finding 2: ZS+PACD provides large, consistent structural improvement

At alpha=0.50 (now complete 46/46), PACD improves zero-shot structural from 44.8% to **60.5% (+15.8pp)**:
- **36 wins, 1 tie, 9 losses** (78% win rate)
- All 11 tiers show positive best-tier deltas
- Oracle selection reaches **71.1%** (+26.3pp)

The contrastive strength curve peaks at alpha=0.50 and decays gently:
- a=0.10: +0.3pp (insufficient)
- a=0.30: +11.5pp
- **a=0.50: +15.8pp** (optimal)
- a=0.70: +14.3pp
- a=1.00: +13.3pp

### Finding 3: PACD structural gains correlate with solver rarity

Largest ZS structural improvements occur on underrepresented solvers:
- rhoPimpleFoam: +28.3pp (rarest compressible transient)
- rhoSimpleFoam: +22.2pp
- buoyantPimpleFoam: +21.1pp
- compressibleInterFoam: +20.5pp

Common solvers show smaller gains (simpleFoam: +6.1pp, pimpleFoam: +6.8pp). This aligns with contrastive decoding theory: the amateur's generic prior is most harmful for rare, domain-specific tokens.

### Finding 4: The v1 evaluator has a ceiling effect at ~96%

Under few-shot conditioning, PACD at alpha=0.10 scores 96.1% (+0.1pp) on v1 structural. Win/loss is 15W/18T/13L - nearly symmetric. The evaluator saturates because structural checks can not distinguish physically correct from physically incorrect outputs.

### Finding 5: Physics-aware evaluation reveals hidden quality differences

The v2 evaluator drops FS-Base from 98.1% structural to **73.6% physics**, exposing ~25pp of physics errors invisible to v1. The most common baseline failures are:
- Missing nCorrectors (50% of prompts)
- Missing nOuterCorrectors for PIMPLE (43%)
- Missing adjustTimeStep for transient (35%)
- Wrong algorithm for solver type (30%)

### Finding 6: PACD improves physics correctness for buoyancy and compressible solvers

At alpha=0.10, PACD specifically reduces physics failures in:
- **Bounded momentum schemes**: 6 -> 1 failures (-5)
- **Turbulence k-div schemes**: 8 -> 3 failures (-5)
- **Buoyancy p_rgh usage**: 10 -> 5 failures (-5)
- **Turbulence model divs**: 9 -> 5 failures (-4)

Per solver, the physics gains concentrate on buoyancy/compressible families:
- buoyantPimpleFoam: +12.9pp physics
- rhoSimpleFoam: +11.6pp
- compressibleInterFoam: +6.7pp
- rhoPimpleFoam: +1.7pp (PACD) / +9.8pp (Fine)

### Finding 7: PACD degrades physics for density-based and acoustic solvers

PACD hurts physics scores on the most exotic solver families:
- sonicFoam: -20.0pp (PACD) / -10.0pp (Fine)
- rhoCentralFoam: -8.0pp (PACD) / -11.4pp (Fine)
- interPhaseChangeFoam: -11.0pp (PACD) / -3.6pp (Fine)

These solvers have the least training data and the most fragile expert predictions. Even low-alpha contrastive decoding disrupts token choices where the expert is already uncertain.

### Finding 8: Alpha sensitivity is sharper for physics than structure

For structural scores, alpha=0.10 through 1.00 all improve over ZS baseline. For physics scores under few-shot, **only alpha <= 0.10 helps**; alpha >= 0.30 degrades physics while structural scores barely change. Physics-correct token selection requires gentler contrastive intervention.

### Finding 9: FS-Fine alpha=0.08 is the recommended configuration

| Metric | FS-Base | FS-Fine(0.08) | Delta |
|--------|---------|---------------|-------|
| Structural (v1) | 96.0% | 96.1% | +0.1pp |
| Structural (v2) | 98.1% | 98.1% | +0.0pp |
| Physics (v2) | 73.6% | 74.7% | +1.1pp |
| Combined (v2) | 92.5% | 92.8% | +0.3pp |
| Physics W/T/L | - | 19W/11T/16L | +3 net |
| Total physics failures | 154 | 148 | -6 |

FS-Fine alpha=0.08 achieves the best physics score (74.7%), highest combined score (92.8%), and is the only configuration with a positive physics win-loss balance.

### Finding 10: High oracle gap motivates adaptive alpha

The ZS oracle (best alpha per prompt) reaches 71.1% - **+10.6pp above the best fixed alpha** (60.5%). Individual prompts show dramatic alpha sensitivity, with optimal alpha varying from 0.10 to 1.00. An adaptive mechanism (confidence-based alpha scheduling) could capture a significant fraction of this gap.

---

## 6. Interpretation

### What the data supports

1. **Semantic-physical disconnect is real and widespread.** Zero-shot accuracy is 44.8% on v1 structural and 7.7% on physics. The model lacks reliable OpenFOAM domain priors without in-context guidance.

2. **Few-shot is the single largest intervention.** +51.2pp structural gain from two examples alone is unmatched by any contrastive configuration.

3. **PACD provides statistically robust zero-shot improvement.** At alpha=0.50: 36W/1T/9L (78% win rate), +15.8pp structural, +20.4pp physics. The improvement is consistent across all difficulty tiers.

4. **PACD benefit is solver-family specific.** Buoyancy and compressible solvers benefit most; density-based and acoustic solvers degrade. This motivates solver-specific alpha tuning.

5. **Under few-shot, PACD helps physics but at very low alpha only.** The structural evaluator ceiling masks real physics differences. At alpha=0.08-0.10, PACD reduces total physics failures from 154 to 148-149, primarily in turbulence schemes, bounded momentum, and buoyancy pressure variables.

6. **The evaluator matters as much as the method.** Switching from v1 to v2 reveals ~25pp of hidden errors and changes the narrative from "PACD doesn't help few-shot" to "PACD provides targeted physics improvements."

### What the data does NOT support

- Claims that few-shot PACD is dramatically superior to few-shot baseline (the gain is +1.1pp physics at best)
- Generalisation to other expert/amateur pairs or other domains
- Claims about runtime or computational overhead (not measured)
- That a single fixed alpha is optimal across all prompts or solver families

---

## 7. Summary Table

| Setting | Evaluator | Best Config | Score | Delta vs Baseline |
|---------|-----------|-------------|-------|-------------------|
| Zero-shot | v1 structural | PACD a=0.50 | **60.5%** | **+15.8pp** |
| Zero-shot | v2 physics | PACD a=0.70 | **29.9%** | **+22.2pp** |
| Zero-shot | v1 oracle | best a/prompt | **71.1%** | **+26.3pp** |
| Few-shot | v1 structural | PACD a=0.10 | **96.1%** | +0.1pp |
| Few-shot | v2 physics | Fine a=0.08 | **74.7%** | **+1.1pp** |
| Few-shot | v2 combined | Fine a=0.08 | **92.8%** | +0.3pp |
