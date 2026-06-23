"""
Same-Budget Replication Study — Execution Validation Analysis.

Extends the static analysis with Tier 1 (parser) and Tier 2 (execution)
results for the same experiment matrix.

Reads foam_run_results.json / foam_validate_results.json from execution
case directories and produces:
  - Table 4: Parser and execution outcomes
  - Table 5: Failure taxonomy

Also updates execution_results.csv and failure_taxonomy.csv.

Usage:
    python analyze_execution.py
    python analyze_execution.py --pairs llama qwen_coder
"""

import argparse
import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
PHASE1_DIR = SCRIPT_DIR.parent.parent / "phase1_code"
PHASE2_DIR = SCRIPT_DIR.parent.parent / "phase2_validation"
RESULTS_DIR = SCRIPT_DIR / "results"
EXEC_DIR = SCRIPT_DIR / "execution_cases"
PROMPTS_FILE = PHASE1_DIR / "prompts.jsonl"
EXECUTION_SUBSET = PHASE2_DIR / "execution_validation" / "execution_subset.jsonl"

sys.path.insert(0, str(PHASE1_DIR))


# ── Parsing helpers from the evaluators ─────────────────────────────────────

def strip_code_fences(text):
    text = re.sub(r"```\w*\n?", "", text)
    return text.strip()


def extract_openfoam_blocks(text):
    text = strip_code_fences(text)
    blocks = {}
    parts = re.split(r"//\s*---\s*([\w/]+)\s*---", text)
    if len(parts) > 1:
        for i in range(1, len(parts), 2):
            name = parts[i].strip().replace("system/", "")
            content = parts[i + 1].strip() if i + 1 < len(parts) else ""
            blocks[name] = content
        return blocks
    foam_parts = re.split(r"(?=FoamFile\s*\{)", text)
    for part in foam_parts:
        part = part.strip()
        if not part:
            continue
        obj_match = re.search(r"object\s+(\w+)\s*;", part)
        if obj_match:
            blocks[obj_match.group(1)] = part
    return blocks


def check_parse_ok(text):
    """Tier 1: check if output parses into 3 files with balanced braces."""
    blocks = extract_openfoam_blocks(text)
    required = {"controlDict", "fvSchemes", "fvSolution"}
    found = set()
    for name in blocks:
        nl = name.lower()
        for req in required:
            if req.lower() in nl:
                found.add(req)

    if len(found) < 3:
        return False, "missing_files"

    for name, content in blocks.items():
        if content.count("{") != content.count("}"):
            return False, "brace_imbalance"
        if "FoamFile" not in content:
            return False, "missing_header"

    return True, "ok"


# ── Data loading ─────────────────────────────────────────────────────────────

def load_execution_subset():
    """Load the 15-prompt execution subset."""
    if not EXECUTION_SUBSET.exists():
        return []
    prompts = []
    with open(EXECUTION_SUBSET) as f:
        for line in f:
            prompts.append(json.loads(line))
    return prompts


def load_results_jsonl(result_dir):
    """Load results.jsonl from a result directory."""
    path = result_dir / "results.jsonl"
    if not path.exists():
        return {}
    entries = {}
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                obj = json.loads(line)
                entries[obj["prompt_index"]] = obj
    return entries


def parse_result_dir_name(dirname):
    m = re.match(r"(\d+)shot_(base|pacd)(?:_a([\d.]+))?", dirname)
    if not m:
        return None
    return {
        "shot_count": int(m.group(1)),
        "decoding": m.group(2),
        "alpha": float(m.group(3)) if m.group(3) else None,
    }


def load_foam_results(path):
    """Load foam execution results JSON."""
    if not path.exists():
        return None
    with open(path) as f:
        return json.load(f)


# ── Tier 1: Parser validation ───────────────────────────────────────────────

def compute_tier1(result_dir, subset_prompts):
    """Compute Tier 1 parse rates for a single experiment."""
    results = load_results_jsonl(result_dir)
    subset_idxs = {p["idx"] for p in subset_prompts}

    total = 0
    parse_ok = 0
    failures = []

    for pidx in sorted(subset_idxs):
        entry = results.get(pidx)
        if entry is None:
            failures.append({"prompt_idx": pidx, "class": "not_generated"})
            total += 1
            continue

        text = entry.get("generated_text", "")
        ok, reason = check_parse_ok(text)
        total += 1
        if ok:
            parse_ok += 1
        else:
            failures.append({"prompt_idx": pidx, "class": reason})

    rate = parse_ok / total if total > 0 else 0.0
    return rate, failures


# ── Table builders ───────────────────────────────────────────────────────────

def build_table4(all_data, subset_prompts):
    """Table 4: Parser and execution outcomes."""
    rows = []
    for (pair, shot, dec), (result_dir, alpha) in sorted(all_data.items()):
        parse_rate, _ = compute_tier1(result_dir, subset_prompts)

        # Execution results from foam_run.sh output (if available)
        # Check both the study execution_cases dir and the phase2 dir
        raw_rate = None
        compat_rate = None
        repair_rate = None

        exp_tag = f"{pair}_{shot}shot_{dec}"
        foam_results_path = EXEC_DIR / exp_tag / "foam_run_results.json"
        foam_data = load_foam_results(foam_results_path)
        if foam_data:
            n = len(foam_data)
            raw_rate = sum(1 for r in foam_data if r.get("convergence") == "completed") / n
            compat_rate = sum(1 for r in foam_data if r.get("compat_completed", False)) / n
            repair_rate = sum(1 for r in foam_data if r.get("repair_completed", False)) / n

        rows.append({
            "model_pair": pair,
            "prompt_count": shot,
            "decoding": dec + (f"(a={alpha:.2f})" if alpha else ""),
            "tier1_parse_rate": round(parse_rate * 100, 1),
            "raw_completion_rate": round(raw_rate * 100, 1) if raw_rate is not None else "N/A",
            "compat_completion_rate": round(compat_rate * 100, 1) if compat_rate is not None else "N/A",
            "repair_completion_rate": round(repair_rate * 100, 1) if repair_rate is not None else "N/A",
        })
    return rows


def build_table5(all_data, subset_prompts):
    """Table 5: Failure taxonomy for raw execution."""
    rows = []
    for (pair, shot, dec), (result_dir, alpha) in sorted(all_data.items()):
        _, failures = compute_tier1(result_dir, subset_prompts)
        counts = Counter(f["class"] for f in failures)
        for cls, count in sorted(counts.items()):
            rows.append({
                "model_pair": pair,
                "prompt_count": shot,
                "decoding": dec + (f"(a={alpha:.2f})" if alpha else ""),
                "failure_class": cls,
                "count": count,
            })
    return rows


def write_csv(rows, filepath):
    if not rows:
        return
    keys = list(rows[0].keys())
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def rows_to_markdown(rows):
    if not rows:
        return ""
    keys = list(rows[0].keys())
    lines = []
    lines.append("| " + " | ".join(keys) + " |")
    lines.append("| " + " | ".join(["---"] * len(keys)) + " |")
    for row in rows:
        vals = [str(row.get(k, "")) for k in keys]
        lines.append("| " + " | ".join(vals) + " |")
    return "\n".join(lines)


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Analyze execution outcomes for replication study"
    )
    parser.add_argument("--pairs", nargs="+", default=None)
    parser.add_argument("--output-dir", type=str, default=None)
    args = parser.parse_args()

    output_dir = Path(args.output_dir) if args.output_dir else SCRIPT_DIR
    os.makedirs(output_dir, exist_ok=True)

    subset_prompts = load_execution_subset()
    if not subset_prompts:
        print("WARNING: execution_subset.jsonl not found; using all prompts")
        # Fall back to all prompts
        with open(PROMPTS_FILE) as f:
            for idx, line in enumerate(f):
                obj = json.loads(line)
                obj["idx"] = idx
                subset_prompts.append(obj)

    # Discover experiment results
    all_data = {}
    if not RESULTS_DIR.exists():
        print(f"ERROR: Results directory {RESULTS_DIR} not found")
        sys.exit(1)

    for pair_dir in sorted(RESULTS_DIR.iterdir()):
        if not pair_dir.is_dir():
            continue
        pair_name = pair_dir.name
        if args.pairs and pair_name not in args.pairs:
            continue
        for exp_dir in sorted(pair_dir.iterdir()):
            if not exp_dir.is_dir():
                continue
            parsed = parse_result_dir_name(exp_dir.name)
            if parsed is None:
                continue
            key = (pair_name, parsed["shot_count"], parsed["decoding"])
            all_data[key] = (exp_dir, parsed["alpha"])

    if not all_data:
        print("No experiment results found.")
        sys.exit(1)

    print(f"Analyzing {len(all_data)} conditions against {len(subset_prompts)} execution prompts")

    t4 = build_table4(all_data, subset_prompts)
    write_csv(t4, output_dir / "execution_results.csv")
    print("\nTable 4: Parser and Execution Outcomes")
    print(rows_to_markdown(t4))

    t5 = build_table5(all_data, subset_prompts)
    write_csv(t5, output_dir / "failure_taxonomy.csv")
    if t5:
        print("\nTable 5: Failure Taxonomy")
        print(rows_to_markdown(t5))

    print(f"\nOutputs: {output_dir}/execution_results.csv, failure_taxonomy.csv")


if __name__ == "__main__":
    main()
