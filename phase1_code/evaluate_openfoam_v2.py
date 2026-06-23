"""
Physics-Aware OpenFOAM Evaluator (Phase 1.2).

Extends the structural evaluator with physics-consistency checks:
  - Solver-algorithm consistency (SIMPLE/PISO/PIMPLE matches application)
  - ddtSchemes-solver consistency (steadyState ↔ steady solver)
  - Turbulence scheme presence and boundedness
  - Relaxation factor reasonableness
  - Multiphase alpha scheme and solver presence
  - Compressible energy scheme presence
  - Buoyancy p_rgh usage
  - PIMPLE outer corrector settings
  - Adaptive time stepping keywords
  - Pressure solver quality
  - Application-prompt match

Usage:
    python evaluate_openfoam_v2.py --results-dir ./results/fewshot_baseline
"""

import argparse
import json
import os
import re
import sys

# ─── Reuse parsing from v1 ───────────────────────────────────────────────────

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

VALID_DDT_SCHEMES = {
    "Euler", "backward", "CrankNicolson", "steadyState", "localEuler",
}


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
        elif part:
            blocks[f"unknown_{len(blocks)}"] = part
    if not blocks:
        blocks["raw"] = text
    return blocks


# ─── Solver physics lookup ───────────────────────────────────────────────────

SOLVER_PROPS = {
    "simpleFoam":                   {"steady": True,  "algorithm": "SIMPLE", "compressible": False, "multiphase": False, "buoyancy": False},
    "pisoFoam":                     {"steady": False, "algorithm": "PISO",   "compressible": False, "multiphase": False, "buoyancy": False},
    "pimpleFoam":                   {"steady": False, "algorithm": "PIMPLE", "compressible": False, "multiphase": False, "buoyancy": False},
    "icoFoam":                      {"steady": False, "algorithm": "PISO",   "compressible": False, "multiphase": False, "buoyancy": False},
    "interFoam":                    {"steady": False, "algorithm": "PIMPLE", "compressible": False, "multiphase": True,  "buoyancy": False},
    "interPhaseChangeFoam":         {"steady": False, "algorithm": "PIMPLE", "compressible": False, "multiphase": True,  "buoyancy": False},
    "compressibleInterFoam":        {"steady": False, "algorithm": "PIMPLE", "compressible": True,  "multiphase": True,  "buoyancy": False},
    "buoyantBoussinesqSimpleFoam":  {"steady": True,  "algorithm": "SIMPLE", "compressible": False, "multiphase": False, "buoyancy": True},
    "buoyantPimpleFoam":            {"steady": False, "algorithm": "PIMPLE", "compressible": True,  "multiphase": False, "buoyancy": True},
    "rhoSimpleFoam":                {"steady": True,  "algorithm": "SIMPLE", "compressible": True,  "multiphase": False, "buoyancy": False},
    "rhoPimpleFoam":                {"steady": False, "algorithm": "PIMPLE", "compressible": True,  "multiphase": False, "buoyancy": False},
    "rhoCentralFoam":               {"steady": False, "algorithm": None,     "compressible": True,  "multiphase": False, "buoyancy": False},
    "sonicFoam":                    {"steady": False, "algorithm": "PISO",   "compressible": True,  "multiphase": False, "buoyancy": False},
}


def prompt_expects_turbulence(prompt_text):
    """Check if the prompt requests turbulent simulation."""
    turb_patterns = [
        r"k-omega", r"k-epsilon", r"kOmegaSST", r"kEpsilon",
        r"SST", r"turbul", r"Re\s*[=>]\s*\d{4}",
        r"Re_?\w*\s*=\s*\d{4,}",
    ]
    for pat in turb_patterns:
        if re.search(pat, prompt_text, re.IGNORECASE):
            return True
    return False


def prompt_expects_adaptive_dt(prompt_text):
    """Check if the prompt requests adaptive time stepping."""
    patterns = [r"adaptive\s+time", r"adjustTimeStep", r"maxCo\s"]
    for pat in patterns:
        if re.search(pat, prompt_text, re.IGNORECASE):
            return True
    return False


# ─── Physics checks ─────────────────────────────────────────────────────────

def physics_check_controldict(content, expected_app, prompt_text, props):
    """Physics-aware controlDict checks."""
    checks = {}

    # 1. Application matches what the prompt asks for
    app_match = re.search(r"application\s+(\w+)\s*;", content)
    declared_app = app_match.group(1) if app_match else None
    checks["app_matches_prompt"] = (declared_app == expected_app)
    checks["_declared_app"] = declared_app

    # 2. ddtSchemes consistency — extract ddt from controlDict comment or
    #    from nearby context, but mainly this is checked in fvSchemes.
    #    Here we check: steady solver shouldn't declare adjustTimeStep yes
    if props["steady"]:
        checks["no_adjustTimeStep_for_steady"] = (
            "adjustTimeStep" not in content
            or not bool(re.search(r"adjustTimeStep\s+yes", content, re.IGNORECASE))
        )
    else:
        # Transient: if prompt asks for adaptive, check it's there
        if prompt_expects_adaptive_dt(prompt_text):
            checks["has_adjustTimeStep"] = bool(
                re.search(r"adjustTimeStep\s+(yes|true)", content, re.IGNORECASE)
            )
            checks["has_maxCo"] = bool(re.search(r"maxCo\b", content))

    # 3. For interFoam-family with adaptive dt: check maxAlphaCo
    if props["multiphase"] and prompt_expects_adaptive_dt(prompt_text):
        checks["has_maxAlphaCo"] = bool(re.search(r"maxAlphaCo\b", content))

    # 4. deltaT reasonableness for solver type
    dt_match = re.search(r"deltaT\s+([\d.eE\-+]+)\s*;", content)
    if dt_match:
        try:
            dt = float(dt_match.group(1))
            if props["steady"]:
                # Steady solvers: deltaT=1 is standard (iteration counter)
                checks["deltaT_ok_for_steady"] = dt >= 0.1
            else:
                checks["deltaT_ok_for_transient"] = 1e-10 < dt < 10
        except ValueError:
            pass

    return checks


def physics_check_fvschemes(content, expected_app, prompt_text, props):
    """Physics-aware fvSchemes checks."""
    checks = {}

    # 1. ddtSchemes matches solver temporality
    ddt_match = re.search(
        r"ddtSchemes\s*\{[^}]*default\s+(\w+)", content, re.DOTALL
    )
    if ddt_match:
        ddt_val = ddt_match.group(1)
        if props["steady"]:
            checks["ddt_is_steadyState"] = (ddt_val == "steadyState")
        else:
            checks["ddt_is_transient"] = (ddt_val != "steadyState")
        checks["_ddt_value"] = ddt_val
    else:
        # No ddt section found — fail the check
        if props["steady"]:
            checks["ddt_is_steadyState"] = False
        else:
            checks["ddt_is_transient"] = False

    # 2. Turbulence-related div schemes
    if prompt_expects_turbulence(prompt_text):
        div_block = ""
        div_match = re.search(r"divSchemes\s*\{(.*?)\}", content, re.DOTALL)
        if div_match:
            div_block = div_match.group(1)

        # Should have k transport scheme
        has_k_scheme = bool(re.search(
            r"div\s*\(\s*phi\s*,\s*k\s*\)", div_block
        ))
        checks["has_turbulence_k_div"] = has_k_scheme

        # Should have omega or epsilon scheme
        has_omega = bool(re.search(
            r"div\s*\(\s*phi\s*,\s*(omega|epsilon)\s*\)", div_block
        ))
        checks["has_turbulence_model_div"] = has_omega

        # 3. Bounded momentum scheme (upwind or limitedLinear, not pure linear)
        u_div = re.search(
            r"div\s*\(\s*phi\s*,\s*U\s*\)\s+(.*?);", div_block
        )
        if u_div:
            u_scheme = u_div.group(1).lower()
            is_bounded = any(kw in u_scheme for kw in [
                "upwind", "linearupwind", "limitedlinear", "bounded",
                "vanLeer", "vanleer", "muscl", "sfcd",
                "limitedcubic", "filteredlinear",
            ])
            checks["momentum_scheme_bounded"] = is_bounded
            checks["_momentum_scheme"] = u_div.group(1).strip()
        else:
            # Check if there's a default div scheme that is bounded
            default_div = re.search(r"default\s+(.*?);", div_block)
            if default_div:
                ds = default_div.group(1).lower()
                checks["momentum_scheme_bounded"] = any(
                    kw in ds for kw in ["upwind", "linearupwind", "bounded", "limitedlinear"]
                )
            else:
                checks["momentum_scheme_bounded"] = False

    # 4. Multiphase alpha div scheme
    if props["multiphase"]:
        div_block = ""
        div_match = re.search(r"divSchemes\s*\{(.*?)\}", content, re.DOTALL)
        if div_match:
            div_block = div_match.group(1)

        has_alpha_div = bool(re.search(
            r"div\s*\(\s*phi\s*,\s*alpha", div_block
        )) or bool(re.search(
            r"div\s*\(\s*phirb\s*,\s*alpha", div_block
        ))
        checks["has_alpha_div_scheme"] = has_alpha_div

    # 5. Compressible energy schemes
    if props["compressible"] and expected_app != "rhoCentralFoam":
        div_block = ""
        div_match = re.search(r"divSchemes\s*\{(.*?)\}", content, re.DOTALL)
        if div_match:
            div_block = div_match.group(1)

        has_energy_div = bool(re.search(
            r"div\s*\(\s*phi\s*,\s*(e|h|K|Ekp|T)\b", div_block
        ))
        checks["has_energy_div_scheme"] = has_energy_div

    # 6. For rhoCentralFoam: check for flux scheme
    if expected_app == "rhoCentralFoam":
        has_flux_scheme = bool(re.search(
            r"fluxScheme\b", content
        )) or bool(re.search(
            r"Kurganov|KNP|Tadmor|HLLC", content, re.IGNORECASE
        ))
        # Also check for vanLeer or upwind in interpolation/div
        checks["has_density_flux_scheme"] = has_flux_scheme

    return checks


def physics_check_fvsolution(content, expected_app, prompt_text, props):
    """Physics-aware fvSolution checks."""
    checks = {}

    # 1. Algorithm matches solver
    if props["algorithm"] is not None:
        has_correct_alg = props["algorithm"] in content
        checks["correct_algorithm"] = has_correct_alg

        # Also check: should NOT have wrong algorithm
        wrong_algs = {"SIMPLE", "PISO", "PIMPLE"} - {props["algorithm"]}
        for wa in wrong_algs:
            # Check if the wrong algorithm appears as a top-level block
            # (not inside a comment or as substring)
            if re.search(rf"\b{wa}\b\s*\{{", content):
                checks["correct_algorithm"] = False
                break
    else:
        # rhoCentralFoam: should NOT have SIMPLE/PISO/PIMPLE blocks
        has_pressure_alg = bool(re.search(
            r"\b(SIMPLE|PISO|PIMPLE)\b\s*\{", content
        ))
        checks["no_pressure_algorithm_for_density_solver"] = not has_pressure_alg

    # 2. Relaxation factors for SIMPLE-based
    if props["algorithm"] == "SIMPLE":
        checks["has_relaxation_factors"] = "relaxationFactors" in content

        # Parse relaxation values
        relax_block = re.search(
            r"relaxationFactors\s*\{(.*?)\}", content, re.DOTALL
        )
        if relax_block:
            relax_text = relax_block.group(1)
            # Also check nested "equations" or "fields" sub-blocks
            inner = re.search(r"\{(.*?)\}", relax_text, re.DOTALL)
            if inner:
                relax_text = relax_text + "\n" + inner.group(1)

            # Pressure relaxation
            p_relax = re.search(
                r'["\']?\bp(?:_rgh)?["\']?\s+([\d.]+)\s*;', relax_text
            )
            if p_relax:
                try:
                    pv = float(p_relax.group(1))
                    checks["p_relaxation_reasonable"] = 0.05 <= pv <= 0.6
                    checks["_p_relaxation"] = pv
                except ValueError:
                    checks["p_relaxation_reasonable"] = False

            # Velocity relaxation
            u_relax = re.search(
                r'["\']?\bU["\']?\s+([\d.]+)\s*;', relax_text
            )
            if u_relax:
                try:
                    uv = float(u_relax.group(1))
                    checks["U_relaxation_reasonable"] = 0.2 <= uv <= 0.95
                    checks["_U_relaxation"] = uv
                except ValueError:
                    checks["U_relaxation_reasonable"] = False

    # 3. PIMPLE outer correctors
    if props["algorithm"] == "PIMPLE":
        noc_match = re.search(r"nOuterCorrectors\s+(\d+)\s*;", content)
        if noc_match:
            noc = int(noc_match.group(1))
            checks["has_outer_correctors"] = True
            checks["outer_correctors_reasonable"] = 1 <= noc <= 20
            checks["_nOuterCorrectors"] = noc
        else:
            checks["has_outer_correctors"] = False

    # 4. nCorrectors present for pressure-velocity coupling
    if props["algorithm"] in ("PISO", "PIMPLE"):
        nc_match = re.search(r"nCorrectors\s+(\d+)\s*;", content)
        if nc_match:
            checks["has_nCorrectors"] = True
            checks["_nCorrectors"] = int(nc_match.group(1))
        else:
            checks["has_nCorrectors"] = False

    # 5. Multiphase: alpha solver present
    if props["multiphase"]:
        has_alpha_solver = bool(re.search(
            r'["\']?alpha\.?\w*["\']?\s*\{', content
        )) or bool(re.search(
            r'["\']?alpha\.water["\']?', content
        ))
        checks["has_alpha_solver"] = has_alpha_solver

        # MULES or smoothSolver for alpha
        nalphas = re.search(r"nAlphaSubCycles\s+(\d+)", content)
        checks["has_nAlphaSubCycles"] = nalphas is not None

    # 6. Buoyancy: p_rgh instead of p
    if props["buoyancy"]:
        has_prgh = bool(re.search(r"\bp_rgh\b", content))
        checks["uses_p_rgh"] = has_prgh

    # 7. Pressure solver quality (GAMG or PCG for pressure)
    p_solver_block = re.search(
        r'["\']?\bp(?:_rgh)?["\']?\s*\{[^}]*solver\s+(\w+)', content
    )
    if p_solver_block:
        p_solver = p_solver_block.group(1)
        checks["pressure_solver_appropriate"] = p_solver in ("GAMG", "PCG")
        checks["_pressure_solver"] = p_solver

    # 8. Tolerance reasonableness
    tol_matches = re.findall(r"tolerance\s+([\d.eE\-+]+)\s*;", content)
    if tol_matches:
        try:
            tols = [float(t) for t in tol_matches]
            checks["tolerances_in_range"] = all(1e-12 <= t <= 1e-2 for t in tols)
        except ValueError:
            checks["tolerances_in_range"] = False

    return checks


# ─── Scoring ─────────────────────────────────────────────────────────────────

INFO_KEYS_V2 = {
    "_declared_app", "_ddt_value", "_momentum_scheme",
    "_p_relaxation", "_U_relaxation", "_nOuterCorrectors",
    "_nCorrectors", "_pressure_solver",
}


def compute_score_v2(block_checks):
    """Compute pass/fail from physics checks only."""
    total = 0
    passed = 0
    fails = []

    for section, checks in block_checks.items():
        for key, val in checks.items():
            if key in INFO_KEYS_V2:
                continue
            if isinstance(val, bool):
                total += 1
                if val:
                    passed += 1
                else:
                    fails.append(f"{section}/{key}")

    return {
        "total_checks": total,
        "passed": passed,
        "failed": total - passed,
        "score_pct": round(100 * passed / total, 1) if total > 0 else 0,
        "fails": fails,
    }


# ─── Structural checks (kept from v1 for combined score) ────────────────────

def check_foam_header(content):
    checks = {}
    checks["has_FoamFile"] = "FoamFile" in content
    checks["has_version"] = bool(re.search(r"version\s+2\.0\s*;", content))
    checks["has_format"] = bool(re.search(r"format\s+ascii\s*;", content))
    checks["has_class"] = bool(re.search(r"class\s+dictionary\s*;", content))
    checks["has_object"] = bool(re.search(r"object\s+\w+\s*;", content))
    return checks


def check_syntax(content):
    checks = {}
    non_comment = []
    for line in content.split("\n"):
        s = line.strip()
        if s.startswith("//") or s.startswith("#"):
            continue
        ci = s.find("//")
        if ci >= 0:
            s = s[:ci]
        non_comment.append(s)
    code_text = "\n".join(non_comment)
    eq = len(re.findall(r"(?<!=)\s*=\s*(?!=)", code_text))
    checks["no_equals_signs"] = eq == 0
    checks["braces_balanced"] = content.count("{") == content.count("}")
    checks["no_markdown"] = "```" not in content
    return checks


def check_structural_controldict(content):
    checks = {}
    for kw in ["application", "startFrom", "stopAt", "endTime",
               "deltaT", "writeControl", "writeInterval"]:
        checks[f"has_{kw}"] = bool(re.search(rf"\b{kw}\b", content))
    app_match = re.search(r"application\s+(\w+)\s*;", content)
    if app_match:
        checks["valid_application"] = app_match.group(1) in VALID_APPLICATIONS
    else:
        checks["valid_application"] = False
    return checks


def check_structural_fvschemes(content):
    checks = {}
    for sec in ["ddtSchemes", "gradSchemes", "divSchemes",
                "laplacianSchemes", "interpolationSchemes", "snGradSchemes"]:
        checks[f"has_{sec}"] = sec in content
    ddt_match = re.search(
        r"ddtSchemes\s*\{[^}]*default\s+(\w+)", content, re.DOTALL
    )
    if ddt_match:
        checks["valid_ddt"] = ddt_match.group(1) in VALID_DDT_SCHEMES
    return checks


def check_structural_fvsolution(content):
    checks = {}
    checks["has_solvers_block"] = bool(re.search(r"\bsolvers\b", content))
    for alg in ("SIMPLE", "PISO", "PIMPLE"):
        if alg in content:
            checks["has_algorithm"] = True
            break
    else:
        checks["has_algorithm"] = "rhoCentralFoam" in content or True
    solver_matches = re.findall(r"solver\s+(\w+)\s*;", content)
    valid = [s for s in solver_matches if s in VALID_SOLVERS]
    checks["has_valid_solvers"] = len(valid) > 0
    return checks


def compute_structural_score(block_checks):
    total = 0
    passed = 0
    for section, checks in block_checks.items():
        for key, val in checks.items():
            if isinstance(val, bool):
                total += 1
                if val:
                    passed += 1
    return {
        "total_checks": total,
        "passed": passed,
        "failed": total - passed,
        "score_pct": round(100 * passed / total, 1) if total > 0 else 0,
    }


# ─── Main evaluation ────────────────────────────────────────────────────────

def evaluate_single_v2(entry, prompt_meta):
    """Evaluate a single generation with physics-aware checks."""
    text = entry.get("generated_text", "")
    blocks = extract_openfoam_blocks(text)

    expected_app = prompt_meta.get("expected_application", "simpleFoam")
    prompt_text = prompt_meta.get("prompt", "")
    props = SOLVER_PROPS.get(expected_app, SOLVER_PROPS["simpleFoam"])

    # Combine all block text for convenience
    all_text = "\n".join(blocks.values())

    # --- Structural checks (v1-style) ---
    structural = {}
    for fname, content in blocks.items():
        s = {}
        s.update(check_foam_header(content))
        s.update(check_syntax(content))
        fl = fname.lower()
        if "controldict" in fl or "raw" in fl:
            s.update(check_structural_controldict(content))
        if "schemes" in fl or "raw" in fl:
            s.update(check_structural_fvschemes(content))
        if "solution" in fl or "raw" in fl:
            s.update(check_structural_fvsolution(content))
        structural[fname] = s

    structural_score = compute_structural_score(structural)

    # --- Physics checks ---
    physics = {}

    # Find the right blocks (or use all_text as fallback)
    cd_text = ""
    fs_text = ""
    fv_text = ""
    for fname, content in blocks.items():
        fl = fname.lower()
        if "controldict" in fl:
            cd_text = content
        elif "schemes" in fl:
            fs_text = content
        elif "solution" in fl:
            fv_text = content

    # Fallback: if only "raw" block, use it for everything
    if not cd_text and "raw" in blocks:
        cd_text = blocks["raw"]
    if not fs_text and "raw" in blocks:
        fs_text = blocks["raw"]
    if not fv_text and "raw" in blocks:
        fv_text = blocks["raw"]

    if cd_text:
        physics["controlDict"] = physics_check_controldict(
            cd_text, expected_app, prompt_text, props
        )
    if fs_text:
        physics["fvSchemes"] = physics_check_fvschemes(
            fs_text, expected_app, prompt_text, props
        )
    if fv_text:
        physics["fvSolution"] = physics_check_fvsolution(
            fv_text, expected_app, prompt_text, props
        )

    physics_score = compute_score_v2(physics)

    # Combined score
    st = structural_score
    ph = physics_score
    combined_total = st["total_checks"] + ph["total_checks"]
    combined_passed = st["passed"] + ph["passed"]
    combined_pct = round(100 * combined_passed / combined_total, 1) if combined_total > 0 else 0

    return {
        "prompt_index": entry.get("prompt_index"),
        "alpha": entry.get("alpha"),
        "amateur_mode": entry.get("amateur_mode"),
        "expected_app": expected_app,
        "blocks_found": list(blocks.keys()),
        "structural_score": structural_score,
        "physics_score": physics_score,
        "combined_score": {
            "total_checks": combined_total,
            "passed": combined_passed,
            "failed": combined_total - combined_passed,
            "score_pct": combined_pct,
        },
        "physics_checks": physics,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Physics-Aware OpenFOAM Evaluator (Phase 1.2)"
    )
    parser.add_argument("--results-dir", type=str, default=None)
    parser.add_argument("--results-file", type=str, default=None,
                        help="Path to a results.jsonl file")
    parser.add_argument("--prompts", type=str, default="prompts.jsonl")
    parser.add_argument("--output", type=str, default=None)
    args = parser.parse_args()

    if args.results_file:
        results_file = args.results_file
    elif args.results_dir:
        results_file = os.path.join(args.results_dir, "results.jsonl")
    else:
        parser.error("Provide --results-file or --results-dir")

    if not os.path.exists(results_file):
        print(f"ERROR: {results_file} not found")
        sys.exit(1)

    # Load prompts
    prompts = []
    with open(args.prompts, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                prompts.append(json.loads(line))

    # Load results
    entries = []
    with open(results_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                entries.append(json.loads(line))

    print(f"\n{'='*70}")
    print("Phase 1.2 - Physics-Aware Evaluation")
    print(f"Source: {results_file}")
    print(f"Entries: {len(entries)}, Prompts: {len(prompts)}")
    print(f"{'='*70}")

    all_evals = []
    for entry in entries:
        pidx = entry.get("prompt_index", 0)
        meta = prompts[pidx] if pidx < len(prompts) else prompts[0]
        ev = evaluate_single_v2(entry, meta)
        all_evals.append(ev)

        print(
            f"  p{ev['prompt_index']:>2} a={ev['alpha']:.2f} | "
            f"struct={ev['structural_score']['score_pct']:5.1f}% "
            f"physics={ev['physics_score']['score_pct']:5.1f}% "
            f"combined={ev['combined_score']['score_pct']:5.1f}%"
            f"  fails={ev['physics_score']['fails']}"
        )

    # Summary
    print(f"\n{'='*70}")
    print("SUMMARY")
    s_scores = [e["structural_score"]["score_pct"] for e in all_evals]
    p_scores = [e["physics_score"]["score_pct"] for e in all_evals]
    c_scores = [e["combined_score"]["score_pct"] for e in all_evals]
    print(f"  Structural avg: {sum(s_scores)/len(s_scores):.1f}%")
    print(f"  Physics    avg: {sum(p_scores)/len(p_scores):.1f}%")
    print(f"  Combined   avg: {sum(c_scores)/len(c_scores):.1f}%")
    print(f"{'='*70}\n")

    # Save
    out_path = args.output or os.path.join(
        args.results_dir, "evaluation_v2.json"
    )
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(all_evals, f, indent=2, default=str)
    print(f"Saved: {out_path}")


if __name__ == "__main__":
    main()
