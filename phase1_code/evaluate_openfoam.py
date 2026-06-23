"""
OpenFOAM Output Evaluator for PACD Experiments.

Reads results.jsonl files and evaluates generated OpenFOAM configurations
for structural validity, keyword correctness, and physical plausibility.

Usage:
    python evaluate_openfoam.py --results-dir ./results/fewshot_baseline
    python evaluate_openfoam.py --results-file ./results/smoke_test/results.jsonl
"""

import argparse
import json
import os
import re
import sys


# ─── Known valid OpenFOAM values ─────────────────────────────────────────────

VALID_APPLICATIONS = {
    "simpleFoam", "pisoFoam", "pimpleFoam", "icoFoam",
    "interFoam", "rhoSimpleFoam", "rhoPimpleFoam",
    "buoyantSimpleFoam", "buoyantPimpleFoam", "buoyantBoussinesqSimpleFoam",
    "potentialFoam", "laplacianFoam", "sonicFoam", "rhoCentralFoam",
    "interPhaseChangeFoam", "compressibleInterFoam",
}

VALID_SOLVERS = {
    "PCG", "PBiCGStab", "PBiCG", "smoothSolver", "GAMG",
    "ICCG", "diagonal", "biCGStab",
}

VALID_PRECONDITIONERS = {
    "DIC", "DILU", "diagonal", "GAMG", "none",
    "FDIC", "symGaussSeidel", "GaussSeidel",
}

VALID_DDT_SCHEMES = {
    "Euler", "backward", "CrankNicolson", "steadyState", "localEuler",
}

VALID_ALGORITHMS = {"PISO", "SIMPLE", "PIMPLE"}


# ─── Parsing helpers ─────────────────────────────────────────────────────────

def strip_code_fences(text: str) -> str:
    """Remove markdown code fences from generated text."""
    text = re.sub(r"```\w*\n?", "", text)
    return text.strip()


def extract_openfoam_blocks(text: str) -> dict:
    """
    Split generated text into separate OpenFOAM file blocks.
    Returns dict mapping filename -> content.
    """
    text = strip_code_fences(text)
    blocks = {}

    # Try splitting by // --- filename --- markers
    parts = re.split(r"//\s*---\s*([\w/]+)\s*---", text)
    if len(parts) > 1:
        for i in range(1, len(parts), 2):
            name = parts[i].strip().replace("system/", "")
            content = parts[i + 1].strip() if i + 1 < len(parts) else ""
            blocks[name] = content
        return blocks

    # Try splitting by FoamFile headers
    foam_parts = re.split(r"(?=FoamFile\s*\{)", text)
    for part in foam_parts:
        part = part.strip()
        if not part:
            continue
        obj_match = re.search(r"object\s+(\w+)\s*;", part)
        if obj_match:
            blocks[obj_match.group(1)] = part
        elif part:
            blocks[f"unknown_{len(blocks)}"] = part

    if not blocks:
        blocks["raw"] = text

    return blocks


# ─── Structural checks ──────────────────────────────────────────────────────

def check_foam_header(content: str) -> dict:
    """Check for valid FoamFile header."""
    checks = {}
    checks["has_FoamFile"] = "FoamFile" in content
    checks["has_version"] = bool(re.search(r"version\s+2\.0\s*;", content))
    checks["has_format"] = bool(re.search(r"format\s+ascii\s*;", content))
    checks["has_class"] = bool(re.search(r"class\s+dictionary\s*;", content))
    checks["has_object"] = bool(re.search(r"object\s+\w+\s*;", content))
    return checks


def check_syntax(content: str) -> dict:
    """Check for common syntax errors."""
    checks = {}

    # Strip comments for analysis
    non_comment_lines = []
    for line in content.split("\n"):
        stripped = line.strip()
        if stripped.startswith("//") or stripped.startswith("#"):
            continue
        comment_idx = stripped.find("//")
        if comment_idx >= 0:
            stripped = stripped[:comment_idx]
        non_comment_lines.append(stripped)

    code_text = "\n".join(non_comment_lines)

    # Check for = signs (wrong OpenFOAM syntax)
    equals_count = len(re.findall(r"(?<!=)\s*=\s*(?!=)", code_text))
    checks["no_equals_signs"] = equals_count == 0
    checks["equals_count"] = equals_count

    # Brace balance
    open_braces = content.count("{")
    close_braces = content.count("}")
    checks["braces_balanced"] = open_braces == close_braces
    checks["brace_diff"] = open_braces - close_braces

    # Check for JSON/YAML artifacts
    checks["no_markdown"] = "```" not in content

    return checks


# ─── Keyword checks ─────────────────────────────────────────────────────────

def check_controldict(content: str) -> dict:
    """Validate controlDict content."""
    checks = {}

    for kw in [
        "application", "startFrom", "stopAt", "endTime",
        "deltaT", "writeControl", "writeInterval",
    ]:
        checks[f"has_{kw}"] = bool(re.search(rf"\b{kw}\b", content))

    # Application value
    app_match = re.search(r"application\s+(\w+)\s*;", content)
    if app_match:
        app = app_match.group(1)
        checks["valid_application"] = app in VALID_APPLICATIONS
        checks["application_value"] = app
    else:
        checks["valid_application"] = False
        checks["application_value"] = None

    # deltaT value
    dt_match = re.search(r"deltaT\s+([\d.eE\-+]+)\s*;", content)
    if dt_match:
        try:
            dt = float(dt_match.group(1))
            checks["deltaT_value"] = dt
            checks["deltaT_positive"] = dt > 0
            checks["deltaT_reasonable"] = 1e-10 < dt < 100
        except ValueError:
            checks["deltaT_value"] = None
            checks["deltaT_positive"] = False
    else:
        checks["deltaT_value"] = None

    # endTime value
    et_match = re.search(r"endTime\s+([\d.eE\-+]+)\s*;", content)
    if et_match:
        try:
            checks["endTime_value"] = float(et_match.group(1))
        except ValueError:
            checks["endTime_value"] = None

    return checks


def check_fvschemes(content: str) -> dict:
    """Validate fvSchemes content."""
    checks = {}

    for section in [
        "ddtSchemes", "gradSchemes", "divSchemes",
        "laplacianSchemes", "interpolationSchemes", "snGradSchemes",
    ]:
        checks[f"has_{section}"] = section in content

    # Check ddt scheme validity
    ddt_match = re.search(
        r"ddtSchemes\s*\{[^}]*default\s+(\w+)", content, re.DOTALL
    )
    if ddt_match:
        scheme = ddt_match.group(1)
        checks["valid_ddt"] = scheme in VALID_DDT_SCHEMES
        checks["ddt_value"] = scheme

    # Check for dangerous unbounded linear in div schemes
    div_match = re.search(
        r"divSchemes\s*\{(.*?)\}", content, re.DOTALL
    )
    if div_match:
        div_text = div_match.group(1)
        has_unbounded = bool(
            re.search(r"div\(phi.*Gauss\s+linear\s*;", div_text)
        )
        checks["potentially_unstable_div"] = has_unbounded

    return checks


def check_fvsolution(content: str) -> dict:
    """Validate fvSolution content."""
    checks = {}

    checks["has_solvers_block"] = bool(re.search(r"\bsolvers\b", content))

    # Check for valid algorithm block
    for alg in VALID_ALGORITHMS:
        if alg in content:
            checks["algorithm"] = alg
            break
    else:
        checks["algorithm"] = None

    # Check solver types
    solver_matches = re.findall(r"solver\s+(\w+)\s*;", content)
    valid_solvers = [s for s in solver_matches if s in VALID_SOLVERS]
    invalid_solvers = [s for s in solver_matches if s not in VALID_SOLVERS]
    checks["solver_names"] = solver_matches
    checks["valid_solver_count"] = len(valid_solvers)
    checks["invalid_solver_names"] = invalid_solvers

    # Relaxation factors
    checks["has_relaxation"] = "relaxationFactors" in content

    # Tolerance values
    tol_matches = re.findall(r"tolerance\s+([\d.eE\-+]+)\s*;", content)
    checks["tolerance_count"] = len(tol_matches)

    return checks


# ─── Scoring ─────────────────────────────────────────────────────────────────

INFO_KEYS = {
    "equals_count", "brace_diff", "application_value", "deltaT_value",
    "endTime_value", "ddt_value", "algorithm", "solver_names",
    "valid_solver_count", "invalid_solver_names", "tolerance_count",
}


def compute_score(block_checks: dict) -> dict:
    """Compute a simple pass/fail score from checks."""
    total = 0
    passed = 0
    critical_fails = []

    for filename, checks in block_checks.items():
        for key, val in checks.items():
            if key in INFO_KEYS:
                continue
            if isinstance(val, bool):
                total += 1
                if val:
                    passed += 1
                elif key.startswith("has_") or key in (
                    "valid_application", "braces_balanced",
                    "no_equals_signs", "no_markdown",
                ):
                    critical_fails.append(f"{filename}/{key}")

    return {
        "total_checks": total,
        "passed": passed,
        "failed": total - passed,
        "score_pct": round(100 * passed / total, 1) if total > 0 else 0,
        "critical_fails": critical_fails,
    }


# ─── Main ────────────────────────────────────────────────────────────────────

def evaluate_single(entry: dict) -> dict:
    """Evaluate a single generation result."""
    text = entry.get("generated_text", "")
    blocks = extract_openfoam_blocks(text)

    all_checks = {}
    for filename, content in blocks.items():
        file_checks = {}
        file_checks.update(check_foam_header(content))
        file_checks.update(check_syntax(content))

        fname_lower = filename.lower()
        if "controldict" in fname_lower or "raw" in fname_lower:
            file_checks.update(check_controldict(content))
        if "schemes" in fname_lower or "raw" in fname_lower:
            file_checks.update(check_fvschemes(content))
        if "solution" in fname_lower or "raw" in fname_lower:
            file_checks.update(check_fvsolution(content))

        all_checks[filename] = file_checks

    score = compute_score(all_checks)

    return {
        "prompt_index": entry.get("prompt_index"),
        "alpha": entry.get("alpha"),
        "amateur_mode": entry.get("amateur_mode"),
        "blocks_found": list(blocks.keys()),
        "checks": all_checks,
        "score": score,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Evaluate PACD OpenFOAM outputs"
    )
    parser.add_argument(
        "--results-file", type=str, default=None,
        help="Path to a results.jsonl file",
    )
    parser.add_argument(
        "--results-dir", type=str, default=None,
        help="Directory containing results.jsonl",
    )
    parser.add_argument(
        "--output", type=str, default=None,
        help="Output evaluation report path (default: <dir>/evaluation.json)",
    )
    args = parser.parse_args()

    if args.results_dir:
        results_file = os.path.join(args.results_dir, "results.jsonl")
    elif args.results_file:
        results_file = args.results_file
    else:
        parser.error("Provide --results-file or --results-dir")

    if not os.path.exists(results_file):
        print(f"ERROR: {results_file} not found")
        sys.exit(1)

    entries = []
    with open(results_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                entries.append(json.loads(line))

    print(f"\n{'='*70}")
    print("PACD Output Evaluation Report")
    print(f"Source: {results_file}")
    print(f"Entries: {len(entries)}")
    print(f"{'='*70}")

    all_evals = []
    for entry in entries:
        ev = evaluate_single(entry)
        all_evals.append(ev)

        prompt_short = entry.get("prompt", "")[:80]
        print(
            f"\n--- Prompt {ev['prompt_index']} | "
            f"alpha={ev['alpha']} | mode={ev['amateur_mode']} ---"
        )
        print(f"  Prompt: {prompt_short}...")
        print(f"  Blocks found: {ev['blocks_found']}")
        print(
            f"  Score: {ev['score']['passed']}/{ev['score']['total_checks']} "
            f"({ev['score']['score_pct']}%)"
        )

        if ev["score"]["critical_fails"]:
            print("  CRITICAL FAILURES:")
            for fail in ev["score"]["critical_fails"]:
                print(f"    - {fail}")

        for filename, checks in ev["checks"].items():
            notable = {
                k: v for k, v in checks.items() if k in INFO_KEYS and v
            }
            if notable:
                print(f"  [{filename}] {notable}")

    # ─── Summary ─────────────────────────────────────────────────────────
    print(f"\n{'='*70}")
    print("SUMMARY")
    scores = [e["score"]["score_pct"] for e in all_evals]
    print(f"  Average score: {sum(scores)/len(scores):.1f}%")
    print(f"  Min score: {min(scores):.1f}%")
    print(f"  Max score: {max(scores):.1f}%")

    valid_header_count = sum(
        1 for e in all_evals
        if any(c.get("has_FoamFile", False) for c in e["checks"].values())
    )
    print(
        f"  Entries with FoamFile header: "
        f"{valid_header_count}/{len(all_evals)}"
    )

    total_critical = sum(
        len(e["score"]["critical_fails"]) for e in all_evals
    )
    print(f"  Total critical failures: {total_critical}")
    print(f"{'='*70}\n")

    # Save evaluation
    if args.output:
        out_path = args.output
    else:
        out_path = results_file.replace("results.jsonl", "evaluation.json")

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(all_evals, f, indent=2, ensure_ascii=False)
    print(f"Detailed evaluation saved to: {out_path}")


if __name__ == "__main__":
    main()
