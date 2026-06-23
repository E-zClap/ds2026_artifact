# Same-Budget Replication & Prompt-Ablation Study — Full Results Report

## 1. Study Design

**Objective**: Test the generalisability and relative contribution of PACD vs few-shot prompting across model families.

| Factor | Levels |
|--------|--------|
| Model pair | Llama 3.1-8B / 3.2-1B, Qwen2.5-Coder-7B / 1.5B |
| Prompt count | 0-shot, 2-shot, 4-shot |
| Decoding | Base, PACD |
| Total conditions | 12 (2 × 3 × 2) |
| Prompts per condition | 46 |

**Frozen alphas**: zero-shot α=0.50, few-shot α=0.08 (from original paper).

---

## 2. Main Scoreboard

### V2 Physics Score (primary metric)

| Condition | Llama | Qwen-Coder |
|-----------|------:|----------:|
| 0-shot base | 5.5 | 43.5 |
| 0-shot PACD | 24.3 | 47.2 |
| 2-shot base | 75.5 | 78.1 |
| 2-shot PACD | 74.3 | 79.8 |
| 4-shot base | 87.4 | 91.3 |
| 4-shot PACD | 87.9 | 91.6 |

**Best overall**: Qwen 4-shot PACD (91.6) > Qwen 4-shot base (91.3) > Llama 4-shot PACD (87.9)

### Full Static Results (all metrics)

| Model | Shots | Decoding | n | V1 Struct | V2 Struct | V2 Physics |
|-------|------:|----------|--:|----------:|----------:|-----------:|
| Llama | 0 | base | 46 | 44.1 | 44.3 | 5.5 |
| Llama | 0 | PACD | 46 | 57.4 | 58.6 | 24.3 |
| Llama | 2 | base | 46 | 96.1 | 98.4 | 75.5 |
| Llama | 2 | PACD | 46 | 95.9 | 98.0 | 74.3 |
| Llama | 4 | base | 46 | 96.3 | 99.3 | 87.4 |
| Llama | 4 | PACD | 46 | 96.3 | 99.5 | 87.9 |
| Qwen | 0 | base | 46 | 68.2 | 68.6 | 43.5 |
| Qwen | 0 | PACD | 46 | 70.7 | 71.6 | 47.2 |
| Qwen | 2 | base | 46 | 97.5 | 99.5 | 78.1 |
| Qwen | 2 | PACD | 46 | 97.7 | 99.8 | 79.8 |
| Qwen | 4 | base | 46 | 97.6 | 100.0 | 91.3 |
| Qwen | 4 | PACD | 46 | 97.4 | 100.0 | 91.6 |

---

## 3. RQ1: Does PACD Generalise Beyond Llama?

**Answer: Partially — the direction is consistent but the magnitude is model-dependent, and significant only for Llama 0-shot.**

### PACD Effect (PACD − Base, on V2 Physics)

| Model | 0-shot | 2-shot | 4-shot |
|-------|-------:|-------:|-------:|
| Llama (delta) | **+18.8 pp** | −1.2 pp | +0.5 pp |
| Llama (p-value) | **0.0001** | 0.489 | 0.830 |
| Llama (Cohen's d) | **0.73** | −0.09 | 0.04 |
| Qwen (delta) | +3.7 pp | +1.8 pp | +0.3 pp |
| Qwen (p-value) | 0.645 | 0.402 | 0.469 |
| Qwen (Cohen's d) | 0.08 | 0.16 | 0.04 |

Key findings:
- **Llama 0-shot**: PACD gives a large, significant boost (+18.8 pp, d=0.73, p<0.001)
- **Qwen 0-shot**: PACD gives only +3.7 pp, **not significant** (p=0.65). CI spans [−9.5, +17.0]
- **2-shot and 4-shot**: PACD has **no significant effect** for either model (all p > 0.2)
- **Interpretation**: PACD is a zero-shot rescue technique for weak baselines. Qwen's already-strong 0-shot (43.5 vs Llama's 5.5) leaves little room for contrastive correction.

---

## 4. RQ2: Prompt Effect vs PACD Effect

### Effect Magnitudes (V2 Physics, base decoding)

| Lever | Llama | Qwen | Average |
|-------|------:|-----:|--------:|
| 0→2 shot | +69.9 pp | +34.6 pp | +52.3 pp |
| 2→4 shot | +11.9 pp | +13.3 pp | +12.6 pp |
| 0→4 shot | **+81.8 pp** | **+47.9 pp** | **+64.8 pp** |
| PACD (avg across shots) | +6.0 pp | +1.9 pp | **+3.9 pp** |

**The prompt effect is ~16× larger than the PACD effect.**

All prompt-effect comparisons are highly significant (p < 0.0001) with large effect sizes:

| Comparison | Llama d | Qwen d |
|------------|--------:|-------:|
| 0→2 shot (base, physics) | 2.96 | 0.92 |
| 2→4 shot (base, physics) | 0.57 | 0.69 |
| 0→4 shot (base, physics) | **3.55** | **1.34** |

### Structure of the Prompt Effect
- **0→2 shot gives a massive structural + physics jump** — Llama: +52 pp struct, +70 pp physics; Qwen: +29 pp struct, +35 pp physics
- **2→4 shot: structural plateau, physics continues climbing** — structural gains are <1 pp (already ~97–100%), but physics gains are +12–13 pp for both models
- This suggests the extra examples teach **physical parameter selection** (schemes, correctors, tolerances) rather than format compliance

---

## 5. RQ3: Cross-Model Comparison (Qwen vs Llama)

### Direct Comparison (Qwen − Llama, same condition, paired by prompt)

| Condition | Delta (pp) | p-value | Cohen's d | Significant? |
|-----------|----------:|--------:|----------:|:------------:|
| 0-shot base (physics) | **+37.9** | **<0.0001** | 0.98 | Yes |
| 0-shot PACD (physics) | **+22.9** | **0.0004** | 0.61 | Yes |
| 2-shot base (physics) | +2.6 | 0.309 | 0.17 | No |
| 2-shot PACD (physics) | **+5.5** | **0.007** | 0.41 | Yes |
| 4-shot base (physics) | +4.0 | 0.153 | 0.28 | No |
| 4-shot PACD (physics) | **+3.8** | **0.016** | 0.34 | Yes |

| Condition | Delta (pp) | p-value | Cohen's d | Significant? |
|-----------|----------:|--------:|----------:|:------------:|
| 0-shot base (struct) | **+24.1** | **<0.0001** | 0.79 | Yes |
| 0-shot PACD (struct) | **+13.4** | **0.007** | 0.49 | Yes |
| 2-shot base (struct) | **+1.3** | **0.002** | 0.41 | Yes |
| 2-shot PACD (struct) | **+1.7** | **0.0001** | 0.73 | Yes |
| 4-shot base (struct) | **+1.3** | **0.001** | 0.55 | Yes |
| 4-shot PACD (struct) | **+1.1** | **0.0004** | 0.59 | Yes |

Key findings:
- **0-shot**: Qwen massively outperforms Llama (d≈1.0 for base). This is the largest effect in the entire study.
- **2-shot & 4-shot**: The gap narrows to ~3–5 pp physics. Significant under PACD but not always under base.
- **Qwen 0-shot base (43.5) already outperforms Llama 0-shot PACD (24.3)** — choosing the right model is more impactful than adding PACD.
- At 4-shot, convergence: Qwen 91.3/91.6 vs Llama 87.4/87.9 — ceiling effects dominate.

---

## 6. Tier-1 Parse Rates (Structural Validity)

| Condition | Llama | Qwen |
|-----------|------:|-----:|
| 0-shot base | **8.7%** | **63.0%** |
| 0-shot PACD | 41.3% | 65.2% |
| 2-shot base | 97.8% | 100.0% |
| 2-shot PACD | 97.8% | 100.0% |
| 4-shot base | 97.8% | 100.0% |
| 4-shot PACD | 100.0% | 100.0% |

- Llama 0-shot base produces parseable OpenFOAM in only 8.7% of cases — PACD rescues this to 41.3%
- Qwen starts at 63% even without examples
- Both models hit 97–100% at 2-shot

---

## 7. Key Takeaways

### Finding 1: Few-shot examples are the dominant lever
Average prompt effect: **+64.8 pp** vs PACD effect: **+3.9 pp** (16× difference). Adding 2 examples achieves more than the entire contrastive decoding pipeline.

### Finding 2: PACD is a zero-shot-only intervention
Statistically significant only for Llama 0-shot (p<0.001, d=0.73). For Qwen 0-shot, the direction is positive but not significant. At 2-shot and 4-shot, PACD's contribution collapses to noise for both models.

### Finding 3: Model choice matters enormously at 0-shot
Qwen 0-shot base (43.5) already outperforms Llama 0-shot PACD (24.3). The choice of base model is a more impactful lever than adding contrastive decoding.

### Finding 4: At high prompt counts, all methods converge
Qwen 4-shot (91.3–91.6) and Llama 4-shot (87.4–87.9) are within ~4 pp. Ceiling effects dominate.

### Finding 5: The 2→4 shot jump is physics-specific
Structural scores plateau at 2-shot (~97–100%), but physics scores gain another +12 pp at 4-shot, suggesting the extra examples teach physical parameter selection rather than format compliance.

### Finding 6: PACD generalises in direction but not in magnitude
The PACD effect is consistently positive at 0-shot for both models, but only reaches significance for the weaker model (Llama). This is consistent with contrastive decoding being a correction for diffuse expert distributions — models that are already well-calibrated at 0-shot benefit less.

---

## 8. Updated Paper Claims

### Original claim (Limitations section):
> "the study uses a single expert-amateur model pair (Llama-3.1-8B / Llama-3.2-1B), and the results may not generalise to other model families"

### Updated evidence:
We now have a second model pair (Qwen2.5-Coder-7B / 1.5B) with full 12-condition data. The results show:
1. PACD's zero-shot structural gain generalises in direction (+2.6 pp Qwen vs +13.3 pp Llama) but at greatly reduced magnitude, and does not reach significance for Qwen (p=0.84 structural, p=0.65 physics).
2. The few-shot prompting dominance generalises strongly — both models show massive 0→2 shot gains.
3. The 2→4 shot physics-specific improvement generalises: +12 pp for both models.
4. Qwen-Coder outperforms Llama at every condition, confirming that model selection is a first-order lever.

---

## 9. Raw Data Files

- `static_results.csv` — Table 1: all 12 conditions
- `prompt_effect.csv` — Table 2: shot-count deltas
- `pacd_effect.csv` — Table 3: PACD deltas
- `execution_results.csv` — Table 4: Tier-1 parse rates
- `statistical_tests.csv` — All paired tests (within-model + cross-model)
| qwen_coder-vs-llama 0shot base v2_physics | 37.94 | 26.51 | 48.64 | 0.0 | 0.98 | 46 |
| qwen_coder-vs-llama 0shot pacd v1_structural | 13.35 | 5.66 | 20.87 | 0.0069 | 0.491 | 46 |
| qwen_coder-vs-llama 0shot pacd v2_physics | 22.91 | 12.2 | 33.22 | 0.0004 | 0.611 | 46 |
| qwen_coder-vs-llama 2shot base v1_structural | 1.32 | 0.35 | 2.18 | 0.0022 | 0.413 | 46 |
| qwen_coder-vs-llama 2shot base v2_physics | 2.59 | -1.69 | 6.89 | 0.309 | 0.174 | 46 |
| qwen_coder-vs-llama 2shot pacd v1_structural | 1.74 | 1.07 | 2.43 | 0.0001 | 0.733 | 46 |
| qwen_coder-vs-llama 2shot pacd v2_physics | 5.5 | 1.75 | 9.38 | 0.0073 | 0.408 | 46 |
| qwen_coder-vs-llama 4shot base v1_structural | 1.27 | 0.63 | 1.93 | 0.0012 | 0.545 | 46 |
| qwen_coder-vs-llama 4shot base v2_physics | 3.95 | 0.04 | 8.3 | 0.1526 | 0.276 | 46 |
| qwen_coder-vs-llama 4shot pacd v1_structural | 1.05 | 0.57 | 1.59 | 0.0004 | 0.59 | 46 |
| qwen_coder-vs-llama 4shot pacd v2_physics | 3.77 | 0.75 | 7.07 | 0.016 | 0.338 | 46 |

## Interpretation

### RQ1: Does the main result generalize beyond Llama?

*To be filled after results are available.*

### RQ2: How large is the prompt effect vs PACD effect?

- Average prompt effect (4-shot vs 0-shot, v2_physics): 59.4 pp
- Average PACD effect (v2_physics): 4.4 pp
- **Prompt count is a larger lever than PACD.**

### RQ3: Does 4-shot improve execution outcomes?

*To be filled after execution validation.*

### Does Qwen outperform Llama?

- Llama avg v2_physics: 59.1
- Qwen-Coder avg v2_physics: 71.9

### Does PACD remain mainly a zero-shot text-quality intervention?

*To be filled after execution validation.*
