"""
Run OpenFOAM on extracted case directories and collect execution metrics.

For each case in execution_cases/, runs:
  1. blockMesh (if blockMeshDict exists)
  2. The target solver application
  3. Checks parse success, run success, convergence

Results are written to execution_results.json.

Prerequisites:
  - OpenFOAM must be installed and sourced (e.g., via Docker or native)
  - Case directories must be prepared with extract_cases.py
  - Boundary conditions (0/) and mesh (blockMeshDict) must be filled in

Usage:
    # Native OpenFOAM:
    python run_and_check.py

    # Via Docker:
    python run_and_check.py --docker openfoam/openfoam:2312

    # Dry run (check parse only, no execution):
    python run_and_check.py --dry-run
"""

import argparse
import json
import os
import re
import subprocess
import time
from pathlib import Path


CASES_DIR = Path(__file__).resolve().parent / "execution_cases"
RESULTS_FILE = Path(__file__).resolve().parent / "execution_results.json"

# Max wall-clock seconds per solver run
MAX_RUNTIME = 300


def detect_application(case_path):
    """Read application from controlDict."""
    cd_path = case_path / "system" / "controlDict"
    if not cd_path.exists():
        return None
    text = cd_path.read_text(errors="replace")
    m = re.search(r"application\s+(\w+)\s*;", text)
    return m.group(1) if m else None


def check_parse(case_path):
    """Check if the system files parse (basic brace-balance and FoamFile check)."""
    issues = []
    for fname in ["controlDict", "fvSchemes", "fvSolution"]:
        fpath = case_path / "system" / fname
        if not fpath.exists():
            issues.append(f"missing system/{fname}")
            continue
        text = fpath.read_text(errors="replace")
        if text.count("{") != text.count("}"):
            issues.append(f"system/{fname}: brace imbalance ({text.count('{')}/{text.count('}')})")
        if "FoamFile" not in text:
            issues.append(f"system/{fname}: no FoamFile header")
    return issues


def run_command(cmd, cwd, timeout=MAX_RUNTIME, docker_image=None):
    """Run a command, optionally in Docker. Returns (returncode, stdout, stderr, elapsed)."""
    if docker_image:
        # Mount case directory into container
        abs_cwd = str(Path(cwd).resolve())
        cmd = [
            "docker", "run", "--rm",
            "-v", f"{abs_cwd}:/case",
            "-w", "/case",
            docker_image,
        ] + cmd

    t0 = time.time()
    try:
        proc = subprocess.run(
            cmd, cwd=str(cwd),
            capture_output=True, text=True,
            timeout=timeout,
        )
        elapsed = time.time() - t0
        return proc.returncode, proc.stdout, proc.stderr, elapsed
    except subprocess.TimeoutExpired:
        return -1, "", "TIMEOUT", time.time() - t0
    except FileNotFoundError:
        return -2, "", "COMMAND_NOT_FOUND", 0.0


def check_convergence(case_path, app):
    """Check if the solver log indicates convergence or early failure."""
    log_path = case_path / f"log.{app}"
    if not log_path.exists():
        return "no_log"

    text = log_path.read_text(errors="replace")
    lines = text.strip().split("\n")

    if not lines:
        return "empty_log"

    # Check for fatal errors
    for line in lines[-50:]:
        if "FOAM FATAL ERROR" in line:
            return "fatal_error"
        if "Foam::error::printStack" in line:
            return "fatal_error"

    # Check if it reached endTime
    if "End" in lines[-1] or "End" in lines[-2] if len(lines) >= 2 else False:
        return "completed"

    # Check for divergence
    for line in lines[-20:]:
        if "unbounded" in line.lower() or "diverging" in line.lower():
            return "diverged"
        if re.search(r"solution singularity", line, re.IGNORECASE):
            return "diverged"

    return "unknown"


def run_case(case_path, docker_image=None, dry_run=False):
    """Run a single OpenFOAM case and return metrics."""
    result = {
        "case": case_path.name,
        "parse_issues": [],
        "parse_ok": False,
        "application": None,
        "mesh_ok": None,
        "run_ok": None,
        "convergence": None,
        "runtime_s": None,
    }

    # Step 1: Parse check
    issues = check_parse(case_path)
    result["parse_issues"] = issues
    result["parse_ok"] = len(issues) == 0

    # Step 2: Detect application
    app = detect_application(case_path)
    result["application"] = app

    if dry_run:
        return result

    if not result["parse_ok"] or app is None:
        return result

    # Step 3: Run blockMesh (if blockMeshDict exists)
    bmd = case_path / "system" / "blockMeshDict"
    if bmd.exists():
        rc, stdout, stderr, elapsed = run_command(
            ["blockMesh"], case_path, docker_image=docker_image
        )
        result["mesh_ok"] = rc == 0
        if rc != 0:
            result["mesh_error"] = stderr[-500:] if stderr else ""
            return result
    else:
        result["mesh_ok"] = None  # No mesh step needed or mesh provided

    # Step 4: Run solver
    rc, stdout, stderr, elapsed = run_command(
        [app], case_path, docker_image=docker_image
    )
    result["run_ok"] = rc == 0
    result["runtime_s"] = round(elapsed, 2)

    # Save log
    log_path = case_path / f"log.{app}"
    with open(log_path, "w") as f:
        f.write(stdout)
        if stderr:
            f.write("\n--- STDERR ---\n")
            f.write(stderr)

    # Step 5: Check convergence
    result["convergence"] = check_convergence(case_path, app)

    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--docker", default=None, help="Docker image name")
    parser.add_argument("--dry-run", action="store_true",
                        help="Only check parse, do not execute")
    args = parser.parse_args()

    if not CASES_DIR.exists():
        print(f"No cases directory at {CASES_DIR}")
        print("Run extract_cases.py first.")
        return

    cases = sorted([d for d in CASES_DIR.iterdir() if d.is_dir()])
    print(f"Found {len(cases)} cases in {CASES_DIR}")
    if args.dry_run:
        print("DRY RUN: parse check only\n")

    all_results = []
    for case_path in cases:
        print(f"  {case_path.name} ...", end=" ", flush=True)
        r = run_case(case_path, docker_image=args.docker, dry_run=args.dry_run)
        all_results.append(r)

        status = "PARSE_OK" if r["parse_ok"] else f"PARSE_FAIL({len(r['parse_issues'])})"
        if not args.dry_run and r["run_ok"] is not None:
            status += f" | RUN={'OK' if r['run_ok'] else 'FAIL'} | {r['convergence']}"
        print(status)

    # Write results
    with open(RESULTS_FILE, "w") as f:
        json.dump(all_results, f, indent=2)
    print(f"\nResults written to {RESULTS_FILE}")

    # Summary
    n = len(all_results)
    parse_ok = sum(1 for r in all_results if r["parse_ok"])
    print(f"\nSummary: {parse_ok}/{n} parse OK", end="")

    if not args.dry_run:
        run_ok = sum(1 for r in all_results if r["run_ok"])
        conv = sum(1 for r in all_results if r["convergence"] == "completed")
        print(f", {run_ok}/{n} run OK, {conv}/{n} converged", end="")
    print()


if __name__ == "__main__":
    main()
