"""
Extract OpenFOAM cases from the replication study for execution validation.

Mirrors phase2_validation/execution_validation/extract_cases.py but
operates on the same-budget study results directory structure.

For each prompt in the execution subset and each experiment condition,
extracts controlDict, fvSchemes, fvSolution and builds a minimal
case directory for OpenFOAM execution.

Usage:
    python extract_study_cases.py
    python extract_study_cases.py --pairs llama qwen_coder
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PHASE1_DIR = SCRIPT_DIR.parent.parent / "phase1_code"
PHASE2_DIR = SCRIPT_DIR.parent.parent / "phase2_validation"
RESULTS_DIR = SCRIPT_DIR / "results"
EXEC_DIR = SCRIPT_DIR / "execution_cases"
EXECUTION_SUBSET = PHASE2_DIR / "execution_validation" / "execution_subset.jsonl"

sys.path.insert(0, str(PHASE1_DIR))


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


TRANSPORT_PROPS = """\
FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    object      transportProperties;
}

nu              nu [ 0 2 -1 0 0 0 0 ] 1e-06;
"""

TURBULENCE_PROPS = """\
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
    RASModel        kOmegaSST;
    turbulence      on;
    printCoeffs     on;
}
"""


def parse_result_dir_name(dirname):
    m = re.match(r"(\d+)shot_(base|pacd)(?:_a([\d.]+))?", dirname)
    if not m:
        return None
    return {
        "shot_count": int(m.group(1)),
        "decoding": m.group(2),
        "alpha": float(m.group(3)) if m.group(3) else None,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Extract OpenFOAM cases from study results"
    )
    parser.add_argument("--pairs", nargs="+", default=None)
    args = parser.parse_args()

    # Load execution subset
    subset = []
    if EXECUTION_SUBSET.exists():
        with open(EXECUTION_SUBSET) as f:
            for line in f:
                subset.append(json.loads(line))
    else:
        print(f"ERROR: {EXECUTION_SUBSET} not found")
        sys.exit(1)

    subset_by_idx = {p["idx"]: p for p in subset}
    print(f"Execution subset: {len(subset)} prompts")

    os.makedirs(EXEC_DIR, exist_ok=True)
    extracted = 0
    skipped = 0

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

            exp_tag = f"{pair_name}_{parsed['shot_count']}shot_{parsed['decoding']}"

            # Load results.jsonl
            rpath = exp_dir / "results.jsonl"
            if not rpath.exists():
                continue
            results = {}
            with open(rpath) as f:
                for line in f:
                    line = line.strip()
                    if line:
                        obj = json.loads(line)
                        results[obj["prompt_index"]] = obj

            for pidx, pmeta in sorted(subset_by_idx.items()):
                entry = results.get(pidx)
                if entry is None:
                    skipped += 1
                    continue

                text = entry.get("generated_text", "")
                blocks = extract_openfoam_blocks(text)

                # Find the 3 required files
                cd_content = None
                fs_content = None
                fv_content = None
                for name, content in blocks.items():
                    nl = name.lower()
                    if "controldict" in nl:
                        cd_content = content
                    elif "schemes" in nl:
                        fs_content = content
                    elif "solution" in nl:
                        fv_content = content

                if not all([cd_content, fs_content, fv_content]):
                    skipped += 1
                    continue

                # Build case directory
                case_dir = EXEC_DIR / f"p{pidx:02d}_{exp_tag}"
                sys_dir = case_dir / "system"
                const_dir = case_dir / "constant"
                zero_dir = case_dir / "0"

                os.makedirs(sys_dir, exist_ok=True)
                os.makedirs(const_dir, exist_ok=True)
                os.makedirs(zero_dir, exist_ok=True)

                with open(sys_dir / "controlDict", "w") as f:
                    f.write(cd_content)
                with open(sys_dir / "fvSchemes", "w") as f:
                    f.write(fs_content)
                with open(sys_dir / "fvSolution", "w") as f:
                    f.write(fv_content)
                with open(const_dir / "transportProperties", "w") as f:
                    f.write(TRANSPORT_PROPS)
                with open(const_dir / "turbulenceProperties", "w") as f:
                    f.write(TURBULENCE_PROPS)
                with open(zero_dir / "README", "w") as f:
                    f.write("Boundary conditions not extracted; "
                            "use blockMesh or provide 0/ fields.\n")

                # Metadata
                with open(case_dir / "case_info.json", "w") as f:
                    json.dump({
                        "prompt_idx": pidx,
                        "prompt_id": pmeta["id"],
                        "solver": pmeta.get("solver", "unknown"),
                        "difficulty": pmeta.get("difficulty", "unknown"),
                        "model_pair": pair_name,
                        "shot_count": parsed["shot_count"],
                        "decoding": parsed["decoding"],
                        "alpha": parsed["alpha"],
                    }, f, indent=2)

                extracted += 1

    print(f"\nExtracted {extracted} cases, skipped {skipped}")
    print(f"Case directory: {EXEC_DIR}")


if __name__ == "__main__":
    main()
