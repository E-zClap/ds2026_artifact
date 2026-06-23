# Phase 2 Validation Report — PACD for OpenFOAM Code Generation

## 1. Overview

This report presents the complete Phase 2 validation of **Physics-Aware Contrastive Decoding (PACD)** applied to OpenFOAM configuration-file generation, spanning four evidence layers: (1) static evaluator scores with statistical significance tests, (2) Tier 1 foamDictionary parse validation, (3) Tier 2 raw execution (model output with no repair), and (4) Tier 2 repair-harness execution. A dual-protocol comparison quantifies how much of the execution success is attributable to the model versus the deterministic repair pipeline.

**Model stack**: Llama-3.1-8B-Instruct (expert, 4-bit) + Llama-3.2-1B scale-decayed (amateur, 4-bit), NVIDIA H100.

**Execution environment**: OpenFOAM Foundation v11 on TSUBAME 4.0 (RHEL 9, GCC 11.4.1, OpenMPI 5.0.2). Solver dispatcher: `foamRun`.

**Benchmark**: 46 prompts, 11 difficulty tiers, 13 solver types. Execution subset: 15 test-split prompts × 4 experiments = 44 cases (ZS-Base n=3, ZS-PACD n=11, FS-Base n=15, FS-Fine n=15).

**Frozen configurations**:

| Setting | Alpha | Evaluator | Rationale |
|---------|-------|-----------|-----------|
| ZS-PACD structural | 0.50 | v1 | Peak W/T/L ratio and mean score |
| ZS-PACD physics | 0.70 | v2 | Peak physics delta |
| FS-Fine physics | 0.08 | v2 | Only very small alpha improves over FS-Base |

---

## 2. Dev/Test Split

A stratified split (seed = 42) was applied over the 46 prompts, alternating assignment within each tier:

| Split | n | Tiers covered | Solver families |
|-------|---|---------------|-----------------|
| Dev | 28 (61%) | All 11 | All 4 |
| Test | 18 (39%) | 10 (missing "easy", n=1 assigned to dev) | All 4 |

**Test-set solver family composition**: buoyancy_compressible (7), common (4), density_exotic (3), multiphase (4).

---

## 3. Layer 1 — Static Evaluator Significance

All tests use paired comparisons (same prompt under baseline vs PACD), 10,000-iteration bootstrap CIs, and Wilcoxon signed-rank tests.

### 3.1 Full Dataset (n = 46)

| Comparison | Mean Delta | 95% Bootstrap CI | Wilcoxon p | Cohen's d | Effect | W/T/L |
|------------|-----------|-------------------|-----------|-----------|--------|-------|
| ZS-Base vs ZS-PACD (a=0.50), v1 structural | **+15.79 pp** | [+9.31, +21.48] | **< 0.0001** | 0.753 | medium | 36/1/9 |
| ZS-Base vs ZS-PACD (a=0.70), v2 physics | **+22.18 pp** | [+13.39, +30.97] | **0.0001** | 0.724 | medium | 30/12/4 |
| FS-Base vs FS-Fine (a=0.08), v2 physics | +1.05 pp | [-2.13, +4.12] | 0.3545 | 0.096 | negligible | 19/11/16 |

### 3.2 Held-Out Test Split (n = 18)

| Comparison | Mean Delta | 95% Bootstrap CI | Wilcoxon p | Cohen's d | Effect | W/T/L |
|------------|-----------|-------------------|-----------|-----------|--------|-------|
| ZS-Base vs ZS-PACD (a=0.50), v1 structural | **+13.89 pp** | [+5.95, +21.27] | **0.0036** | 0.807 | large | 12/1/5 |
| ZS-Base vs ZS-PACD (a=0.70), v2 physics | **+24.36 pp** | [+10.19, +37.71] | **0.0088** | 0.800 | large | 12/4/2 |
| FS-Base vs FS-Fine (a=0.08), v2 physics | +0.95 pp | [-5.54, +7.03] | 0.5349 | 0.068 | negligible | 8/2/8 |

### 3.3 Solver-Family Analysis

| Family | n | Base Mean | PACD Mean | Delta | 95% CI | Wilcoxon p | Cohen's d |
|--------|---|-----------|-----------|-------|--------|-----------|-----------|
| buoyancy_compressible | 16 | 40.0% | 59.4% | **+19.35 pp** | [+10.63, +26.36] | **0.0038** | **1.170** |
| common | 15 | 48.5% | 63.8% | **+15.25 pp** | [+7.17, +23.16] | **0.0076** | **0.924** |
| density_exotic | 9 | 46.3% | 59.1% | +12.78 pp | [-10.74, +30.67] | 0.2031 | 0.375 |
| multiphase | 6 | 45.5% | 57.6% | +12.15 pp | [-2.19, +27.03] | 0.4375 | 0.579 |

Kruskal-Wallis cross-group heterogeneity: H = 1.316, p = 0.73 (no evidence that PACD benefit varies by solver family).

---

## 4. Layer 2 — Tier 1: foamDictionary Parse Validation

Each case's system/ files (controlDict, fvSchemes, fvSolution) were parsed by OpenFOAM's `foamDictionary` utility. A case passes Tier 1 if all three files parse without error.

| Experiment | OK | Fail | Total | Pass Rate |
|:-----------|---:|-----:|------:|----------:|
| ZS-Base | 0 | 3 | 3 | **0%** |
| ZS-PACD | 1 | 10 | 11 | **9%** |
| FS-Base | 12 | 3 | 15 | **80%** |
| FS-Fine | 12 | 3 | 15 | **80%** |
| **Total** | **25** | **19** | **44** | **57%** |

**Key finding**: foamDictionary parsing is a *necessary but not sufficient* condition for execution. Even cases that pass Tier 1 fail universally in raw execution (Section 5), because foamDictionary checks syntax only — it cannot detect missing sub-dictionaries (wallDist, PIMPLE) that the solver requires at runtime.

---

## 5. Layer 3 — Tier 2A: No-Repair Execution

The no-repair protocol runs the model's output through environment setup only (controlDict patching, blockMesh, boundary condition files, transport/turbulence properties) with **no sanitizer and no repair stages**. This isolates the model's native ability to produce executable configurations.

### 5.1 Aggregate Results

| Experiment | n | Mesh OK | Init OK | Steps OK | Completed |
|:-----------|--:|--------:|--------:|---------:|----------:|
| ZS-Base | 3 | 0 | 0 | 0 | **0** |
| ZS-PACD | 11 | 0 | 0 | 0 | **0** |
| FS-Base | 15 | 14 | 0 | 0 | **0** |
| FS-Fine | 15 | 15 | 0 | 0 | **0** |
| **Total** | **44** | **29** | **0** | **0** | **0** |

**No model output, from any experiment, completes even solver initialization without repair.**

Few-shot cases generate meshable blockMeshDicts (14-15/15), but every single one fails at `foamRun` initialization due to schema-level errors invisible to foamDictionary parsing.

### 5.2 No-Repair Failure Taxonomy

| Failure Class | Count | Description |
|:--------------|------:|:------------|
| `wallDist` undefined | 12 | Missing `wallDist{}` sub-dictionary in fvSchemes — required by OpenFOAM 11 for RAS turbulence models |
| `PIMPLE` undefined | 11 | fvSolution uses legacy SIMPLE/PISO algorithm block instead of the unified PIMPLE block required by `foamRun` |
| Mesh parameter lookup | 8 | blockMeshDict references undefined geometric parameters |
| `ill-defined` entry | 3 | Malformed dictionary entries (missing semicolons, wrong nesting) |
| `invalid first` character | 2 | Non-ASCII or markup characters leaked into dictionary files |
| No controlDict / no application | 4 | Model output was not extractable as OpenFOAM dictionaries |
| Other | 4 | Various: EOF in scheme dict, nHat lookup, segfault |

The two dominant failure classes — `wallDist` undefined (12) and `PIMPLE` undefined (11) — account for **52% of all 44 failures** and reflect a systematic training-data gap: OpenFOAM 11 introduced the unified `foamRun` dispatcher and mandatory `wallDist{}` block, and the observed failures are consistent with underrepresentation or inconsistent representation of OpenFOAM 11-specific schema patterns in the model's training distribution.

### 5.3 Per-Experiment Failure Breakdown

| Failure Class | FS-Base | FS-Fine | ZS-Base | ZS-PACD |
|:--------------|--------:|--------:|--------:|--------:|
| wallDist | 5 | 7 | 0 | 0 |
| PIMPLE | 7 | 4 | 0 | 0 |
| ill-defined | 1 | 2 | 0 | 0 |
| invalid char | 1 | 1 | 0 | 0 |
| mesh fail | 1 | 0 | 2 | 8 |
| other | 0 | 1 | 1 | 3 |

Few-shot cases fail at initialization (wallDist/PIMPLE), while zero-shot cases fail earlier at mesh generation.

---

## 5b. Layer 3b — Tier 2B: Compatibility-Only Execution

The compatibility-only protocol applies **only** OF11 schema fixes — `wallDist{}` injection, SIMPLE/PISO→PIMPLE conversion, VoF pcorr/alpha solvers, and `bounded` keyword correction — without any sanitizer, brace reconstruction, scheme invention, or file replacement. This isolates the effect of version-specific schema adaptation from content repair.

### 5b.1 Aggregate Results

| Experiment | n | Mesh OK | Init OK | Steps OK | Completed |
|:-----------|--:|--------:|--------:|---------:|----------:|
| ZS-Base | 3 | 0 | 0 | 0 | **0** |
| ZS-PACD | 11 | 0 | 0 | 0 | **0** |
| FS-Base | 15 | 14 | 11 | 11 | **8** |
| FS-Fine | 15 | 15 | 11 | 11 | **10** |
| **Total** | **44** | **29** | **22** | **22** | **18** |

### 5b.2 Key Finding: Compat Rescues 64% of All Completions

Of the 28 cases that eventually complete under full repair, **18 (64%) need only OF11 compatibility fixes**. The remaining 10 require content repair (scheme invention, brace reconstruction, or sanitization).

### 5b.3 Compat-Level Failure Classes

Cases that pass compat but fail to complete (4 cases with steps but no completion):

| Case | Steps | Failure | What Repair Adds |
|:-----|------:|:--------|:-----------------|
| p4_fs_base | 1 | Discretisation scheme not specified | Content repair fills missing scheme entries |
| p7_fs_base | 1 | Wrong token type (expected word, found label) | Content repair fixes number-where-word errors |
| p44_fs_base | 1 | Unknown discretisation scheme (Gauss) | Content repair adds missing interpolation part |
| p15_fs_fine | 4 | Floating point exception (signal crash) | Content repair stabilizes scheme values |

Cases that fail compat at init (7 cases):

| Case | Error | Root Cause |
|:-----|:------|:-----------|
| p43_fs_base | PIMPLE undefined | Broken braces prevent PIMPLE injection (needs brace repair) |
| p9_fs_base | Invalid first character | Non-ASCII characters (needs sanitizer) |
| p31_fs_base | Read beyond EOF | Malformed file structure (needs sanitizer) |
| p2_fs_fine | Invalid first character | Non-ASCII characters (needs sanitizer) |
| p21_fs_fine | ill-defined primitiveEntry | Malformed div scheme entries |
| p43_fs_fine | ill-defined primitiveEntry | Malformed div scheme entries |
| p44_fs_fine | Read beyond EOF | Malformed file structure (needs sanitizer) |

### 5b.4 Zero-Shot at Compat Level: No Progress

Both ZS-Base and ZS-PACD show **0 mesh OK** in compat mode (identical to raw). Since mesh generation occurs before compat stages, and compat does not run the sanitizer (Stage 0), zero-shot outputs remain un-meshable. The 6 extra meshes in repair mode (29→35) are entirely attributable to the sanitizer converting garbled LLM output into parseable dictionaries.

---

## 6. Layer 4 — Tier 2C: Repair-Harness Execution

The repair-harness protocol adds a sanitizer (Stage 0), brace reconstruction, and deterministic content-repair stages (Stages 3c-3h) on top of the compatibility fixes. This represents the strongest executable pathway.

### 6.1 Aggregate Results

| Experiment | n | Mesh OK | Init OK | Steps OK | Completed |
|:-----------|--:|--------:|--------:|---------:|----------:|
| ZS-Base | 3 | 1 | 0 | 0 | **0** |
| ZS-PACD | 11 | 4 | 2 | 2 | **2** |
| FS-Base | 15 | 15 | 15 | 15 | **14** |
| FS-Fine | 15 | 15 | 14 | 14 | **12** |
| **Total** | **44** | **35** | **31** | **31** | **28** |

### 6.2 Per-Case Outcomes (Non-Completed Cases)

| Case | Stage | Failure |
|:-----|:------|:--------|
| p7_zs_base | run | PIMPLE undefined (even repair could not fix this case) |
| p9_zs_base | mesh | blockMeshDict parameter lookup error |
| p21_zs_base | skip | No controlDict in model output |
| p2_zs_pacd | mesh | Malformed dictionary entry |
| p4_zs_pacd | run | EOF in scheme dictionary |
| p7_zs_pacd | skip | No application keyword |
| p9_zs_pacd | mesh | Parameter lookup error |
| p21_zs_pacd | skip | No application keyword |
| p30_zs_pacd | run | Attempt to read beyond EOF |
| p31_zs_pacd | mesh | Parameter lookup error |
| p34_zs_pacd | mesh | Parameter lookup error |
| p37_zs_pacd | skip | No application keyword |
| p2_fs_fine | run | Wrong token type (Scalar expected) — 1 step completed |
| p21_fs_fine | run | Unknown discretisation scheme (Gauss) — 1 step completed |
| p43_fs_fine | run | ill-defined primitiveEntry (div scheme) |
| p44_fs_base | run | Unknown discretisation scheme (Gauss) — 1 step completed |

### 6.3 Repair-Mode Completion Rates

| Metric | ZS-Base | ZS-PACD | FS-Base | FS-Fine |
|:-------|--------:|--------:|--------:|--------:|
| Completion rate | 0/3 (0%) | 2/11 (18%) | 14/15 (93%) | 12/15 (80%) |

Few-shot baseline achieves the highest completion rate (93%), driven by the repair harness fixing wallDist and PIMPLE issues post-generation. FS-Fine is slightly lower (80%) due to three runtime errors that the repair harness cannot address (wrong token types, unknown schemes).

---

## 7. Three-Protocol Comparison

Each case is run under all three protocols (no-repair, compat-only, full repair) on the same extracted files, enabling precise attribution of execution success to each repair tier.

### 7.1 Protocol Cascade Summary

| | No-Repair | Compat-Only | Full Repair |
|:-----------|:---:|:---:|:---:|
| **ZS-Base completed** | 0 | 0 | 0 |
| **ZS-PACD completed** | 0 | 0 | 2 |
| **FS-Base completed** | 0 | 8 | 14 |
| **FS-Fine completed** | 0 | 10 | 12 |
| **Total completed** | **0** | **18** | **28** |

### 7.2 Attribution: What Each Tier Rescues

| Transition | Rescued | McNemar p | Interpretation |
|:-----------|--------:|:----------|:---------------|
| No-repair → Compat | +18 | < 0.0001 | OF11 schema fixes (wallDist, PIMPLE) are the single largest factor |
| Compat → Repair | +10 | 0.0020 | Sanitizer + content repair rescues an additional 10 cases |
| **No-repair → Repair** | **+28** | **< 0.0001** | **All completions require post-processing** |

- **64% of all completions** (18/28) need only compatibility fixes — no content invention, no brace reconstruction.
- **36% of all completions** (10/28) need content repair beyond compatibility fixes.
- **0 cases** were broken by a higher repair tier (compat never degraded a raw success; repair never degraded a compat success).

### 7.3 Per-Prompt Protocol Cascade

| PID | Solver | Raw | Compat | Repair |
|:----|:-------|:---:|:------:|:------:|
| p2 | simpleFoam | ✗ | FS-B:✓ | FS-B:✓ |
| p4 | interFoam | ✗ | FS-F:✓ | FS-B:✓ FS-F:✓ |
| p7 | simpleFoam | ✗ | FS-F:✓ | FS-B:✓ FS-F:✓ |
| p9 | pimpleFoam | ✗ | FS-F:✓ | FS-B:✓ FS-F:✓ |
| p12 | pimpleFoam | ✗ | FS-B:✓ FS-F:✓ | FS-B:✓ FS-F:✓ |
| p15 | buoyantBoussinesqSimpleFoam | ✗ | FS-B:✓ | FS-B:✓ FS-F:✓ ZS-P:✓ |
| p20 | buoyantPimpleFoam | ✗ | FS-B:✓ FS-F:✓ | FS-B:✓ FS-F:✓ ZS-P:✓ |
| p21 | interFoam | ✗ | FS-B:✓ | FS-B:✓ |
| p22 | interFoam | ✗ | FS-B:✓ FS-F:✓ | FS-B:✓ FS-F:✓ |
| p30 | buoyantPimpleFoam | ✗ | FS-F:✓ | FS-B:✓ FS-F:✓ |
| p31 | rhoSimpleFoam | ✗ | FS-F:✓ | FS-B:✓ FS-F:✓ |
| p34 | buoyantPimpleFoam | ✗ | FS-B:✓ FS-F:✓ | FS-B:✓ FS-F:✓ |
| p37 | compressibleInterFoam | ✗ | FS-B:✓ FS-F:✓ | FS-B:✓ FS-F:✓ |
| p43 | rhoPimpleFoam | ✗ | ✗ | FS-B:✓ |
| p44 | interPhaseChangeFoam | ✗ | ✗ | FS-F:✓ |

### 7.4 What the Repair Tiers Do

**Compatibility tier** (18 cases rescued from no-repair):

| Fix | Description | All few-shot cases |
|:----|:------------|:------------------:|
| wallDist{} injection | Adds mandatory sub-dictionary to fvSchemes for turbulent solvers | 100% affected |
| PIMPLE conversion | Converts SIMPLE/PISO → PIMPLE for `foamRun` dispatcher | 100% affected |
| VoF solver entries | Adds pcorr, alpha.water, rhoFinal solvers to fvSolution | VoF cases |
| bounded keyword | Removes invalid `bounded` usage outside divSchemes | ~50% affected |

**Content-repair tier** (10 additional cases rescued from compat):

| Fix | Description | Cases |
|:----|:------------|------:|
| Sanitizer (Stage 0) | Strips non-ASCII, markdown artifacts, fixes file structure | 4 (mesh-enabling) |
| Scheme content repair | Fills missing/invalid discretization scheme entries | 4 (runtime errors) |
| Brace reconstruction | Fixes fvSolution brace balance for PIMPLE injection | 2 |

### 7.5 Repair Burden by Experiment

Every completed case required both fvSchemes and fvSolution modifications:

| Experiment | n (with mesh) | Brace repair | Compat FVS | Compat Sol | Content FVS | Content Sol | File replaced |
|:-----------|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| ZS-Base | 1 | 0 | 1/1 | 1/1 | 1/1 | 0/1 | 0 |
| ZS-PACD | 4 | 0 | 4/4 | 4/4 | 4/4 | 0/4 | 0 |
| FS-Base | 15 | 1 | 15/15 | 15/15 | 15/15 | 10/15 | 0 |
| FS-Fine | 15 | 1 | 15/15 | 15/15 | 15/15 | 11/15 | 0 |

---

## 8. Cross-Layer Evidence Synthesis

The four validation layers reveal a progressive narrowing of the quality funnel:

| Layer | What It Tests | ZS-Base | ZS-PACD | FS-Base | FS-Fine |
|:------|:--------------|--------:|--------:|--------:|--------:|
| Static v1 (structural) | Dictionary keywords, block presence | 44.8% | 60.5% | 96.0% | 96.1% |
| Static v2 (physics) | Solver-physics consistency | 7.7% | 29.9% | 73.6% | 74.7% |
| Tier 1 (foamDictionary) | OpenFOAM parser acceptance | 0% | 9% | 80% | 80% |
| Tier 2 No-Repair (execution) | `foamRun` completion, no repair | 0% | 0% | 0% | 0% |
| Tier 2 Compat (execution) | `foamRun` completion, compat only | 0% | 0% | 53% | 67% |
| Tier 2 Repair (execution) | `foamRun` completion, full repair | 0% | 18% | 93% | 80% |

### 8.1 The Gap Between Static Scores and Execution

The most important finding of Phase 2 is the **chasm between static evaluator performance and raw execution success**:

- FS-Fine achieves 96.1% structural and 74.7% physics scores, yet **0% no-repair execution**.
- FS-Base achieves 96.0% structural and 73.6% physics, yet **0% no-repair execution**.
- Even Tier 1 (foamDictionary parse) at 80% pass rate translates to **0% no-repair execution**.

The three-protocol cascade reveals a clean decomposition of the gap:

1. **Compat-only fixes** (wallDist, PIMPLE, pcorr) rescue **18/28 completions (64%)**. These are pure schema/version mismatches — the model's content is correct but written for the wrong API.
2. **Content repair** (sanitizer, scheme invention, brace reconstruction) rescues **10/28 completions (36%)**. These reflect genuine content errors in the model output.
3. **Zero-shot cases are categorically blocked at mesh generation**, before any compat or content fix can help. The compat tier provides zero additional rescues for either ZS-Base or ZS-PACD.

The static evaluators measure whether the *right keywords and structures are present*. No-repair execution requires that every keyword, sub-dictionary, and scheme name match the exact expectations of the running solver — a far more stringent test. The two dominant failure modes (wallDist undefined, PIMPLE undefined) are version-specific requirements of OpenFOAM 11 that no static rule-checker can anticipate without being tightly coupled to the solver version.

### 8.2 Where PACD's Contribution Actually Lives

PACD's measurable contribution is confined to the static-score layer:

| Evidence Type | PACD Effect | Significance |
|:-------------|:------------|:-------------|
| Zero-shot structural score | +15.8 pp | p < 0.0001 |
| Zero-shot physics score | +22.2 pp | p = 0.0001 |
| Tier 1 parse rate (ZS) | 0% → 9% | marginal |
| Tier 2 no-repair completion (ZS) | 0% → 0% | none |
| Tier 2 compat completion (ZS) | 0% → 0% | none |
| Tier 2 repair completion (ZS) | 0% → 18% | directional |
| Few-shot any layer | negligible | n.s. |

PACD improves the *quality of the raw text* as measured by static rules and, in the zero-shot repair pathway, enables 2 additional cases to reach completion by producing output that is close enough for the repair harness to fix. But PACD alone does not produce executable output.

---

## 9. Summary of Evidence

| Claim | Evidence | Strength |
|:------|:---------|:---------|
| ZS-PACD improves structural correctness | +15.8 pp, CI [+9.3, +21.5], p < 0.0001, d = 0.75 | **Strong** |
| Structural effect holds on unseen test data | +13.9 pp, CI [+6.0, +21.3], p = 0.004, d = 0.81 | **Strong** |
| ZS-PACD improves physics correctness | +22.2 pp, CI [+13.4, +31.0], p = 0.0001, d = 0.72 | **Strong** |
| Physics effect holds on test data | +24.4 pp, CI [+10.2, +37.7], p = 0.009, d = 0.80 | **Strong** |
| No evidence of solver-family heterogeneity detected at current sample sizes | Kruskal-Wallis p = 0.73 | **Not rejected** |
| FS-Fine improves over FS-Base | +1.1 pp, CI [-2.1, +4.1], p = 0.35, d = 0.10 | **Weak** (n.s.) |
| PACD produces executable output (no-repair) | 0/44 completed in all experiments | **Refuted** |
| Compat fixes rescue majority of few-shot cases | 0→18 completed, McNemar p < 0.0001 | **Strong** |
| PACD shows zero compat-level advantage | ZS-Base 0/3, ZS-PACD 0/11 at compat | **Refuted** |
| Content repair rescues additional cases beyond compat | 18→28, McNemar p = 0.002 | **Strong** |
| Few-shot + repair = strongest pathway | 14/15 FS-Base completed with repair (93%) | **Strong** |
| ZS-PACD produced repair-assisted completions where ZS-Base did not | 0/3 → 2/11 repair completions (unequal n) | **Suggestive** (small n, unbalanced) |

---

## 10. Limitations

1. **Alpha selection was not held out.** The frozen alphas were chosen over all 46 prompts; the dev/test split provides partial mitigation but is not a strict train/test protocol for hyperparameter search.
2. **Sample sizes per family are small** (6-16), limiting power for between-group comparisons.
3. **Single model pair.** Results are for Llama-3.1-8B + Llama-3.2-1B only; generalization to other expert/amateur pairs is untested.
4. **Execution subset is 15/46 prompts.** The execution validation covers the test-split subset; some tiers (easy, medium) are sparsely represented.
5. **OpenFOAM version specificity.** The dominant raw-mode failures (wallDist, PIMPLE) are specific to OpenFOAM Foundation v11's unified solver interface. Results may differ on older OpenFOAM versions or OpenCFD forks.
6. **Repair harness is project-specific.** The 28 completed cases reflect the capabilities of a hand-crafted repair pipeline, not a generalizable tool. The harness would need re-engineering for different solver versions or simulation frameworks.
7. **Static evaluators overstate model quality.** The 96% structural / 74% physics scores map to 0% raw execution, indicating that the evaluators miss critical version-specific schema requirements.

---

## 11. Honest Claims and Recommended Framing

Based on the full evidence, the following claims are **supported**:

1. **PACD improves zero-shot pre-execution quality.** Static structural scores rise from 44.8% to 60.5% (+15.8 pp, p < 0.0001) and physics scores from 7.7% to 29.9% (+22.2 pp, p = 0.0001). This is a real, significant, medium-to-large effect on the quality of generated text.

2. **OpenFOAM execution requires stricter schema/version compliance than static metrics reveal.** The gap between 80% Tier 1 parse rate and 0% raw execution exposes a fundamental mismatch between what rule-based evaluators check and what a running solver demands.

3. **Few-shot context plus deterministic repair is currently the strongest path to executable cases.** FS-Base + repair achieves 93% completion (14/15), far exceeding any zero-shot approach.

4. **PACD may improve repairability.** In the execution subset, only ZS-PACD produced any repair-assisted completions (2/11), whereas ZS-Base produced none (0/3). This is directionally positive but does not establish a statistically secure advantage: the groups have unequal n, and the base rate of 0/3 has wide uncertainty.

The following claims from the original proposal are **too strong** given the evidence:

| Original Claim | Reality |
|:---------------|:--------|
| "enforces physical invariants" | PACD shifts token probabilities; it does not enforce any hard constraint. 0/44 raw executions succeed. |
| "preserving structural and mathematical validity" | Structural scores improve but remain at 60.5% (zero-shot). No mathematical validity is preserved in the executable sense. |
| "match multi-agent reflection" | Untested. The 0% raw execution rate means single-pass PACD is not competitive with systems that use execution-grounded loops. |
| "easy and fast to execute" | The repair harness required ~2,570 lines of bash and 21+ iteration cycles to achieve 28/44 completions. |

---

## 12. Recommended Paper Language

### For the static-score contribution:

> PACD (α = 0.50) improved zero-shot structural correctness by +13.9 percentage
> points on a held-out test set of 18 prompts (95% CI: [+6.0, +21.3], Wilcoxon
> p = 0.004, Cohen's d = 0.81). Physics-aware scoring showed an even larger gain
> of +24.4 pp (95% CI: [+10.2, +37.7], p = 0.009, d = 0.80) at α = 0.70.
> Few-shot PACD provided no significant additional benefit over the few-shot
> baseline (Δ = +1.0 pp, p = 0.35), consistent with limited incremental headroom under the current evaluator,
> especially for structural correctness.

### For the execution-grounded validation:

> We conducted a three-protocol execution validation on 44 cases (15 prompts × 4
> experiments) using OpenFOAM Foundation v11 on TSUBAME 4.0. Each case was run
> under (a) no-repair, (b) compatibility-only (OF11 schema fixes: wallDist,
> PIMPLE conversion, VoF solver entries), and (c) full repair (schema + content
> fixes: sanitizer, scheme invention, brace reconstruction).
>
> Under no-repair execution, zero cases completed across all experiments,
> including few-shot configurations that score 96% on static structural metrics.
> Compatibility-only fixes rescued 18/44 cases (McNemar p < 0.0001), all from
> few-shot experiments; no zero-shot case benefited from compatibility fixes
> alone. Full repair rescued an additional 10 cases beyond compatibility
> (McNemar p = 0.002), reaching 28/44 total. Few-shot baseline plus full repair
> achieved the highest rate (14/15, 93%).
>
> The three-protocol decomposition reveals that 64% of all completions (18/28)
> require only version-schema fixes — the model's content is correct but
> written for the wrong OpenFOAM API. The remaining 36% (10/28) need content
> repair for genuine generation errors (broken schemes, malformed files, brace
> imbalance). Zero-shot PACD shows zero advantage at the compatibility level
> (0/11 completed vs 0/3 baseline); its 2 repair-level completions are entirely
> attributable to the sanitizer enabling mesh generation, not to schema fixes.
>
> These results demonstrate that (1) static evaluator scores systematically
> overstate model capability relative to execution reality, (2) the majority of
> execution failures stem from version-specific schema mismatches rather than
> content errors, and (3) a lightweight compatibility layer may be a more
> practical deployment target than a full repair pipeline.

---

*Generated from Phase 2 validation scripts and TSUBAME 4.0 HPC execution results.*
*Static tools: 10,000-iteration bootstrap, Wilcoxon signed-rank, Kruskal-Wallis, Mann-Whitney U, Cohen's d.*
*Execution tools: foam_validate.sh (Tier 1), foam_run.sh --mode raw|compat|repair (Tier 2), analyze_foam_results.py (multi-protocol comparison).*
