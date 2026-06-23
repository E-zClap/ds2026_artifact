"""
Extract generated OpenFOAM system files and build runnable case directories.

For each prompt in the execution subset, extracts the generated controlDict /
fvSchemes / fvSolution from the results and assembles a minimal OpenFOAM case
directory with template 0/, constant/, and the generated system/ files.

Produces:
    execution_cases/<prompt_id>_<experiment>/
        system/controlDict
        system/fvSchemes
        system/fvSolution
        system/blockMeshDict           ← from template
        constant/transportProperties    ← from template
        constant/turbulenceProperties   ← from template
        0/                             ← from template

Experiments extracted:
    - zeroshot_baseline
    - zeroshot_pacd (α = 0.50)
    - fewshot_baseline
    - fewshot_pacd_fine (α = 0.08)

Usage:
    python extract_cases.py              # extract from execution_subset.jsonl
    python extract_cases.py --all         # extract from all 46 prompts
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config import EXPERIMENTS, FROZEN_ALPHA, PROMPTS_FILE


CASE_DIR = Path(__file__).resolve().parent / "execution_cases"
SUBSET_FILE = Path(__file__).resolve().parent / "execution_subset.jsonl"

# Which experiments to extract (label → (results_dir_key, alpha_or_None))
EXTRACT_CONFIGS = {
    "zs_base":  ("zs_base", None),
    "zs_pacd":  ("zs_pacd", FROZEN_ALPHA["zs_pacd_structural"]),
    "fs_base":  ("fs_base", None),
    "fs_fine":  ("fs_fine", FROZEN_ALPHA["fs_pacd"]),
}


def strip_code_fences(text):
    text = re.sub(r"```\w*\n?", "", text)
    return text.strip()


def extract_blocks(text):
    """Extract controlDict, fvSchemes, fvSolution from generated text."""
    text = strip_code_fences(text)
    blocks = {}

    # Try separator-based split first
    parts = re.split(r"//\s*---\s*([\w/]+)\s*---", text)
    if len(parts) > 1:
        for i in range(1, len(parts), 2):
            name = parts[i].strip().replace("system/", "")
            content = parts[i + 1].strip() if i + 1 < len(parts) else ""
            blocks[name] = content
        return blocks

    # Try FoamFile-based split
    foam_parts = re.split(r"(?=FoamFile\s*\{)", text)
    for part in foam_parts:
        part = part.strip()
        if not part:
            continue
        obj_match = re.search(r"object\s+(\w+)\s*;", part)
        if obj_match:
            blocks[obj_match.group(1)] = part

    return blocks


def find_result_file(results_dir, prompt_id, alpha=None):
    """Find the .txt result file for a given prompt and alpha."""
    idx = int(prompt_id.replace("p", ""))

    if alpha is not None:
        # Actual naming: prompt000_alpha0.50.txt
        exact = results_dir / f"prompt{idx:03d}_alpha{alpha:.2f}.txt"
        if exact.exists():
            return exact
        return None

    # Baseline: try common alpha values
    for a in [0.50, 0.10, 0.30, 0.70, 1.00]:
        exact = results_dir / f"prompt{idx:03d}_alpha{a:.2f}.txt"
        if exact.exists():
            return exact
    return None


def load_result_text(results_dir, prompt_id, alpha=None):
    """Load the generated text for a prompt."""
    txt_file = find_result_file(results_dir, prompt_id, alpha)
    if txt_file and txt_file.exists():
        return txt_file.read_text(encoding="utf-8", errors="replace")

    # Fallback: read from results.jsonl
    jsonl = results_dir / "results.jsonl"
    if jsonl.exists():
        idx = int(prompt_id.replace("p", ""))
        with open(jsonl, encoding="utf-8", errors="replace") as f:
            for line in f:
                entry = json.loads(line)
                eidx = entry.get("prompt_idx", entry.get("idx", -1))
                ealpha = entry.get("alpha")
                if eidx == idx:
                    if alpha is None or (ealpha is not None and abs(float(ealpha) - alpha) < 0.005):
                        return entry.get("generated_text", entry.get("text", ""))
    return None


# ── Minimal OpenFOAM case templates ─────────────────────────────────────────

def write_template_files(case_path, solver):
    """Write minimal template files so OpenFOAM can attempt to run."""

    # constant/transportProperties
    tp_path = case_path / "constant" / "transportProperties"
    tp_path.parent.mkdir(parents=True, exist_ok=True)
    tp_path.write_text("""\
FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    object      transportProperties;
}

nu              [0 2 -1 0 0 0 0] 1e-06;
""")

    # constant/turbulenceProperties
    turb_path = case_path / "constant" / "turbulenceProperties"
    turb_path.write_text("""\
FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    object      turbulenceProperties;
}

simulationType  RAS;

RAS
{
    RASModel    kOmegaSST;
    turbulence  on;
    printCoeffs on;
}
""")

    # Minimal 0/ directory (empty placeholder - actual BCs are solver-specific)
    zero_dir = case_path / "0"
    zero_dir.mkdir(parents=True, exist_ok=True)
    readme = zero_dir / "README"
    readme.write_text("Boundary conditions must be added for the specific case.\n"
                      "This is a placeholder for execution validation.\n")


def main():
    parser = argparse.ArgumentParser(description="Extract OpenFOAM cases")
    parser.add_argument("--all", action="store_true",
                        help="Extract from all 46 prompts (not just execution subset)")
    args = parser.parse_args()

    if args.all:
        # Load all prompts directly
        subset = []
        with open(PROMPTS_FILE) as f:
            for idx, line in enumerate(f):
                obj = json.loads(line.strip())
                subset.append({
                    "id": f"p{idx}",
                    "idx": idx,
                    "difficulty": obj.get("difficulty", ""),
                    "solver": obj.get("solver", obj.get("expected_application", "")),
                    "prompt": obj.get("prompt", ""),
                })
        print(f"Using ALL {len(subset)} prompts")
        # Update execution_subset.jsonl so downstream analysis picks up all prompts
        with open(SUBSET_FILE, "w", encoding="utf-8") as f:
            for s in subset:
                f.write(json.dumps(s, ensure_ascii=False) + "\n")
        print(f"  Updated {SUBSET_FILE} with {len(subset)} entries")
    elif SUBSET_FILE.exists():
        subset = []
        with open(SUBSET_FILE) as f:
            for line in f:
                subset.append(json.loads(line))
    else:
        print(f"No execution subset found at {SUBSET_FILE}")
        print("Run select_subset.py first, or use --all for all prompts.")
        return

    print(f"Extracting cases for {len(subset)} prompts × {len(EXTRACT_CONFIGS)} experiments")

    CASE_DIR.mkdir(parents=True, exist_ok=True)

    extracted = 0
    failed = 0

    for prompt in subset:
        pid = prompt["id"]
        solver = prompt["solver"]

        for exp_label, (exp_key, alpha) in EXTRACT_CONFIGS.items():
            results_dir = EXPERIMENTS[exp_key]
            text = load_result_text(results_dir, pid, alpha)

            case_name = f"{pid}_{exp_label}"
            case_path = CASE_DIR / case_name

            if text is None:
                print(f"  SKIP {case_name}: no result found")
                failed += 1
                continue

            blocks = extract_blocks(text)
            if not blocks:
                print(f"  SKIP {case_name}: no blocks extracted")
                failed += 1
                continue

            # Write system/ files
            sys_dir = case_path / "system"
            sys_dir.mkdir(parents=True, exist_ok=True)

            for block_name, content in blocks.items():
                safe_name = block_name.replace("/", "_")
                (sys_dir / safe_name).write_text(content, encoding="utf-8")

            # Write template files
            write_template_files(case_path, solver)

            extracted += 1

    print(f"\nExtracted: {extracted} cases, Failed: {failed}")
    print(f"Cases written to: {CASE_DIR}")


if __name__ == "__main__":
    main()
