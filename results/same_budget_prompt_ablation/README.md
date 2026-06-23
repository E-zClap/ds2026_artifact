# Same-Budget Replication & Prompt-Ablation Study

Extension of the PACD OpenFOAM benchmark to test:

1. **RQ1 – Generalization**: Do PACD gains hold beyond the Llama pair?
2. **RQ2 – Prompt vs PACD effect**: How much improvement comes from more in-context examples vs contrastive decoding?
3. **RQ3 – Execution**: Does 4-shot improve Tier-2 execution outcomes?

## Model Pairs

| Name | Expert | Amateur | PACD OK? |
|------|--------|---------|----------|
| llama | Llama-3.1-8B-Instruct | Llama-3.2-1B | ✓ |
| qwen_coder | Qwen2.5-Coder-7B-Instruct | Qwen2.5-Coder-1.5B-Instruct | ✓ (verify) |
| qwen_general | Qwen2.5-7B-Instruct | Qwen2.5-1.5B-Instruct | ✓ (verify) |

## Conditions

- **Prompt counts**: 0-shot, 2-shot, 4-shot
- **Decoding**: base (greedy/sampling) vs PACD (α from frozen policy)
- **Total**: 6 conditions per model pair (3 shots × 2 decoding)

## Quick Start

```bash
# 1. Verify tokenizer compatibility for new pairs
python check_tokenizer_compat.py

# 2. (Optional) Run alpha sweep for Qwen pairs on dev split
python run_alpha_sweep.py --pair qwen_coder

# 3. Run full pipeline
bash Makefile.sh all

# Or run stages individually:
bash Makefile.sh generate    # generation for all pairs × conditions
bash Makefile.sh evaluate    # V1 + V2 evaluation
bash Makefile.sh analyze     # tables, figures, statistical tests
bash Makefile.sh execution   # extract cases for OpenFOAM execution
```

## File Inventory

| File | Purpose |
|------|---------|
| `study_config.py` | Central configuration: model pairs, alphas, experiment matrix |
| `run_study.sh` | Bash orchestration for all generation runs |
| `Makefile.sh` | Single-command reproducible pipeline |
| `check_tokenizer_compat.py` | Verify PACD compatibility before running |
| `run_alpha_sweep.py` | Dev-only alpha sweep for new model families |
| `analyze_study.py` | Tables 1–3: static scores, prompt effect, PACD effect |
| `analyze_execution.py` | Tables 4–5: parser validation, failure taxonomy |
| `generate_figures.py` | 4 publication-ready figures (PNG + PDF) |
| `extract_study_cases.py` | Extract OpenFOAM cases for Tier-2 execution |

## Outputs

### Tables (CSV + Markdown)

- **Table 1**: Static results — model × shots × decoding × {V1, V2-struct, V2-physics}
- **Table 2**: Prompt effect — Δ(2→0), Δ(4→2), Δ(4→0) per metric
- **Table 3**: PACD effect — Δ(PACD−base) per pair/shot, with bootstrap CI and effect size
- **Table 4**: Execution funnel — parse rate, raw/compat/repair completion
- **Table 5**: Failure taxonomy — class counts per condition

### Figures (PNG + PDF)

1. Grouped bar of static scores across shot counts
2. 4-panel execution pass rates
3. Prompt-effect vs PACD-effect comparison
4. Stacked failure taxonomy

### Report

`summary_report.md` — auto-generated with interpretation, significance, and answers to RQ1–RQ3.

## Frozen Alpha Policy

| Condition | Alpha |
|-----------|-------|
| 0-shot (all pairs) | 0.50 |
| 2-shot / 4-shot (all pairs) | 0.08 |

If these values produce poor results for Qwen, run `run_alpha_sweep.py` on the dev split and update `study_config.py`.

## Dependencies

Same as Phase 1 (`phase1_code/requirements.txt`) plus:
- `scipy` (Wilcoxon test, already in requirements)
- `matplotlib` (figures)

## PACD Incompatibility

If `check_tokenizer_compat.py` reports FAIL for a pair:
1. Set `pacd_compatible=False` in `study_config.py` for that pair
2. The study will run only the base-decoding prompt ablation (0/2/4-shot)
3. Document the incompatibility in the final report
