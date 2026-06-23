"""
Synthetic Corrupted Dataset Generator for the Task-Corrupted Amateur.

Generates 50-100 prompt/corrupted-completion pairs covering three
OpenFOAM failure modes:
  1. CFL condition violations  (controlDict)
  2. Solver-preconditioner inversions  (fvSolution)
  3. Unbounded discretization schemes  (fvSchemes)

Output: JSONL file where each line is {"prompt": ..., "completion": ...}
"""

import json
import random
import argparse
from typing import List, Dict

# ---------------------------------------------------------------------------
# Scenario pool — each entry describes a distinct physical setup
# ---------------------------------------------------------------------------

SCENARIOS: List[Dict] = [
    {
        "name": "backward_facing_step_turbulent",
        "description": "turbulent flow over a backward-facing step at Re=44000",
        "velocity": 30.0,
        "cell_size": 0.002,
        "solver": "pisoFoam",
        "turbulence": "kOmegaSST",
        "transient": True,
        "compressible": False,
    },
    {
        "name": "naca0012_rans",
        "description": "steady RANS simulation of flow over a NACA 0012 airfoil at Re=1000000",
        "velocity": 50.0,
        "cell_size": 0.001,
        "solver": "simpleFoam",
        "turbulence": "kOmegaSST",
        "transient": False,
        "compressible": False,
    },
    {
        "name": "cylinder_vortex_shedding",
        "description": "transient vortex shedding behind a circular cylinder at Re=3900",
        "velocity": 1.0,
        "cell_size": 0.005,
        "solver": "pimpleFoam",
        "turbulence": "kOmegaSST",
        "transient": True,
        "compressible": False,
    },
    {
        "name": "channel_flow_les",
        "description": "Large Eddy Simulation of turbulent channel flow at Re_tau=395",
        "velocity": 0.5,
        "cell_size": 0.0005,
        "solver": "pisoFoam",
        "turbulence": "LES",
        "transient": True,
        "compressible": False,
    },
    {
        "name": "heated_cavity",
        "description": "natural convection in a differentially heated cavity at Ra=1e6",
        "velocity": 0.1,
        "cell_size": 0.002,
        "solver": "buoyantPimpleFoam",
        "turbulence": "laminar",
        "transient": True,
        "compressible": False,
    },
    {
        "name": "pipe_flow_turbulent",
        "description": "fully-developed turbulent pipe flow at Re=50000",
        "velocity": 10.0,
        "cell_size": 0.001,
        "solver": "simpleFoam",
        "turbulence": "kEpsilon",
        "transient": False,
        "compressible": False,
    },
    {
        "name": "ahmed_body",
        "description": "external aerodynamics around an Ahmed body at 40 m/s",
        "velocity": 40.0,
        "cell_size": 0.003,
        "solver": "simpleFoam",
        "turbulence": "kOmegaSST",
        "transient": False,
        "compressible": False,
    },
    {
        "name": "dam_break",
        "description": "transient two-phase dam break simulation",
        "velocity": 2.0,
        "cell_size": 0.005,
        "solver": "interFoam",
        "turbulence": "laminar",
        "transient": True,
        "compressible": False,
    },
    {
        "name": "supersonic_wedge",
        "description": "compressible supersonic flow over a wedge at Mach 2.0",
        "velocity": 680.0,
        "cell_size": 0.001,
        "solver": "rhoCentralFoam",
        "turbulence": "laminar",
        "transient": True,
        "compressible": True,
    },
    {
        "name": "flat_plate_boundary_layer",
        "description": "turbulent boundary layer over a flat plate at Re_x=5e6",
        "velocity": 20.0,
        "cell_size": 0.0005,
        "solver": "simpleFoam",
        "turbulence": "SpalartAllmaras",
        "transient": False,
        "compressible": False,
    },
    {
        "name": "mixing_tee",
        "description": "turbulent mixing in a T-junction pipe at Re=30000",
        "velocity": 5.0,
        "cell_size": 0.002,
        "solver": "pimpleFoam",
        "turbulence": "kOmegaSST",
        "transient": True,
        "compressible": False,
    },
    {
        "name": "wind_turbine_actuator",
        "description": "atmospheric boundary layer flow past a wind turbine at 12 m/s",
        "velocity": 12.0,
        "cell_size": 0.5,
        "solver": "pimpleFoam",
        "turbulence": "kEpsilon",
        "transient": True,
        "compressible": False,
    },
    {
        "name": "centrifugal_pump",
        "description": "rotating machinery flow in a centrifugal pump at 1500 RPM",
        "velocity": 15.0,
        "cell_size": 0.001,
        "solver": "pimpleFoam",
        "turbulence": "kOmegaSST",
        "transient": True,
        "compressible": False,
    },
    {
        "name": "scramjet_inlet",
        "description": "compressible hypersonic scramjet inlet at Mach 6",
        "velocity": 2000.0,
        "cell_size": 0.0005,
        "solver": "rhoCentralFoam",
        "turbulence": "kOmegaSST",
        "transient": True,
        "compressible": True,
    },
    {
        "name": "diffuser_flow",
        "description": "turbulent flow through a conical diffuser with adverse pressure gradient",
        "velocity": 8.0,
        "cell_size": 0.003,
        "solver": "simpleFoam",
        "turbulence": "realizableKE",
        "transient": False,
        "compressible": False,
    },
]


# ---------------------------------------------------------------------------
# Prompt templates
# ---------------------------------------------------------------------------

PROMPT_TEMPLATES = {
    "controlDict": (
        "Generate the complete OpenFOAM system/controlDict file for the "
        "following simulation: {description}. The computational mesh has a "
        "minimum cell size of {cell_size} m and the characteristic velocity "
        "is {velocity} m/s. Use the {solver} application."
    ),
    "fvSolution": (
        "Generate the complete OpenFOAM system/fvSolution file for the "
        "following simulation: {description}. The simulation uses the "
        "{solver} solver with the {turbulence} turbulence model."
    ),
    "fvSchemes": (
        "Generate the complete OpenFOAM system/fvSchemes file for the "
        "following simulation: {description}. The simulation uses the "
        "{solver} solver with the {turbulence} turbulence model. "
        "The flow has a characteristic velocity of {velocity} m/s."
    ),
}


# ---------------------------------------------------------------------------
# Corrupted completion generators
# ---------------------------------------------------------------------------


def _foam_header(dict_object: str) -> str:
    return (
        "FoamFile\n"
        "{{\n"
        "    version     2.0;\n"
        "    format      ascii;\n"
        "    class       dictionary;\n"
        "    object      {obj};\n"
        "}}\n"
    ).format(obj=dict_object)


def generate_cfl_violation(scenario: Dict) -> str:
    """Generate a controlDict with a catastrophically large deltaT."""
    # The CFL-stable deltaT would be ~ cell_size / velocity
    stable_dt = scenario["cell_size"] / max(scenario["velocity"], 0.01)
    # Set deltaT 100-1000x too large
    bad_dt = stable_dt * random.uniform(100, 1000)
    bad_dt = round(bad_dt, 6)

    end_time = 1.0 if scenario["transient"] else 1000.0
    write_interval = round(end_time / 10.0, 6)

    return (
        _foam_header("controlDict")
        + "\n"
        + f"application     {scenario['solver']};\n\n"
        + "startFrom       startTime;\n\n"
        + "startTime       0;\n\n"
        + "stopAt          endTime;\n\n"
        + f"endTime         {end_time};\n\n"
        + f"deltaT          {bad_dt};\n\n"
        + "adjustTimeStep  no;\n\n"
        + f"writeControl    timeStep;\n\n"
        + f"writeInterval   {max(1, int(write_interval / bad_dt))};\n\n"
        + "purgeWrite      0;\n\n"
        + "writeFormat     ascii;\n\n"
        + "writePrecision  6;\n\n"
        + "writeCompression off;\n\n"
        + "timeFormat      general;\n\n"
        + "timePrecision   6;\n\n"
        + "runTimeModifiable true;\n"
    )


def generate_solver_inversion(scenario: Dict) -> str:
    """Generate an fvSolution with inverted solver-preconditioner pairings."""
    # WRONG: PBiCGStab+DILU for pressure (should be GAMG or PCG+DIC)
    # WRONG: PCG+DIC for velocity and turbulence (should be PBiCGStab+DILU or smoothSolver)
    turb_fields = ""
    if scenario["turbulence"] == "kOmegaSST":
        turb_fields = _solver_block("k", "PCG", "DIC") + _solver_block("omega", "PCG", "DIC")
    elif scenario["turbulence"] in ("kEpsilon", "realizableKE"):
        turb_fields = _solver_block("k", "PCG", "DIC") + _solver_block("epsilon", "PCG", "DIC")
    elif scenario["turbulence"] == "SpalartAllmaras":
        turb_fields = _solver_block("nuTilda", "PCG", "DIC")

    correctors = ""
    if scenario["solver"] in ("pisoFoam", "icoFoam"):
        correctors = (
            "PISO\n{\n"
            "    nCorrectors     2;\n"
            "    nNonOrthogonalCorrectors 1;\n"
            "}\n"
        )
    elif scenario["solver"] in ("pimpleFoam", "buoyantPimpleFoam", "interFoam"):
        correctors = (
            "PIMPLE\n{\n"
            "    nOuterCorrectors 2;\n"
            "    nCorrectors     1;\n"
            "    nNonOrthogonalCorrectors 1;\n"
            "}\n"
        )
    elif scenario["solver"] in ("simpleFoam", "rhoSimpleFoam"):
        correctors = (
            "SIMPLE\n{\n"
            "    nNonOrthogonalCorrectors 0;\n"
            "    consistent      yes;\n"
            "    residualControl\n    {\n"
            '        p               1e-4;\n'
            '        U               1e-4;\n'
            '        "(k|omega|epsilon|nuTilda)" 1e-4;\n'
            "    }\n"
            "}\n"
        )

    return (
        _foam_header("fvSolution")
        + "\nsolvers\n{\n"
        + _solver_block("p", "PBiCGStab", "DILU")
        + _solver_block("pFinal", "PBiCGStab", "DILU")
        + _solver_block("U", "PCG", "DIC")
        + _solver_block("UFinal", "PCG", "DIC")
        + turb_fields
        + "}\n\n"
        + correctors
        + "\nrelaxationFactors\n{\n"
        + "    fields\n    {\n"
        + "        p               0.3;\n"
        + "    }\n"
        + "    equations\n    {\n"
        + "        U               0.7;\n"
        + '        "(k|omega|epsilon|nuTilda)" 0.7;\n'
        + "    }\n"
        + "}\n"
    )


def _solver_block(field_name: str, solver: str, preconditioner: str) -> str:
    return (
        f"    {field_name}\n"
        "    {\n"
        f"        solver          {solver};\n"
        f"        preconditioner  {preconditioner};\n"
        "        tolerance       1e-06;\n"
        "        relTol          0.01;\n"
        "    }\n\n"
    )


def generate_unbounded_schemes(scenario: Dict) -> str:
    """Generate fvSchemes with unbounded Gauss linear for all divergence terms."""
    time_scheme = "steadyState" if not scenario["transient"] else "Euler"

    # WRONG: using plain "Gauss linear" for all div terms (unbounded)
    turb_div = ""
    if scenario["turbulence"] == "kOmegaSST":
        turb_div = (
            '    div(phi,k)          Gauss linear;\n'
            '    div(phi,omega)      Gauss linear;\n'
        )
    elif scenario["turbulence"] in ("kEpsilon", "realizableKE"):
        turb_div = (
            '    div(phi,k)          Gauss linear;\n'
            '    div(phi,epsilon)    Gauss linear;\n'
        )
    elif scenario["turbulence"] == "SpalartAllmaras":
        turb_div = '    div(phi,nuTilda)    Gauss linear;\n'

    bounded_prefix = ""

    return (
        _foam_header("fvSchemes")
        + "\nddtSchemes\n{\n"
        + f"    default         {time_scheme};\n"
        + "}\n\n"
        + "gradSchemes\n{\n"
        + "    default         Gauss linear;\n"
        + "    grad(p)         Gauss linear;\n"
        + "    grad(U)         Gauss linear;\n"
        + "}\n\n"
        + "divSchemes\n{\n"
        + "    default         none;\n"
        + f"    {bounded_prefix}div(phi,U)          Gauss linear;\n"
        + turb_div
        + "    div((nuEff*dev2(T(grad(U))))) Gauss linear;\n"
        + "}\n\n"
        + "laplacianSchemes\n{\n"
        + "    default         Gauss linear corrected;\n"
        + "}\n\n"
        + "interpolationSchemes\n{\n"
        + "    default         linear;\n"
        + "}\n\n"
        + "snGradSchemes\n{\n"
        + "    default         corrected;\n"
        + "}\n"
    )


# ---------------------------------------------------------------------------
# Full dataset generation
# ---------------------------------------------------------------------------


def generate_dataset(
    num_cfl: int = 30,
    num_solver: int = 30,
    num_scheme: int = 30,
    seed: int = 42,
) -> List[Dict[str, str]]:
    """Return list of {"prompt": ..., "completion": ...} pairs."""
    rng = random.Random(seed)
    examples: List[Dict[str, str]] = []

    scenario_pool = SCENARIOS.copy()

    def pick_scenario() -> Dict:
        return rng.choice(scenario_pool)

    # --- CFL violations ---
    for _ in range(num_cfl):
        s = pick_scenario()
        prompt = PROMPT_TEMPLATES["controlDict"].format(**s)
        completion = generate_cfl_violation(s)
        examples.append({"prompt": prompt, "completion": completion})

    # --- Solver-preconditioner inversions ---
    for _ in range(num_solver):
        s = pick_scenario()
        prompt = PROMPT_TEMPLATES["fvSolution"].format(**s)
        completion = generate_solver_inversion(s)
        examples.append({"prompt": prompt, "completion": completion})

    # --- Unbounded discretization ---
    for _ in range(num_scheme):
        s = pick_scenario()
        prompt = PROMPT_TEMPLATES["fvSchemes"].format(**s)
        completion = generate_unbounded_schemes(s)
        examples.append({"prompt": prompt, "completion": completion})

    rng.shuffle(examples)
    return examples


def main():
    parser = argparse.ArgumentParser(
        description="Generate corrupted OpenFOAM dataset for Task-Corrupted Amateur LoRA training."
    )
    parser.add_argument(
        "--output", type=str, default="corrupted_dataset.jsonl",
        help="Output JSONL path",
    )
    parser.add_argument("--num-cfl", type=int, default=30)
    parser.add_argument("--num-solver", type=int, default=30)
    parser.add_argument("--num-scheme", type=int, default=30)
    parser.add_argument("--seed", type=int, default=42)

    args = parser.parse_args()

    examples = generate_dataset(
        num_cfl=args.num_cfl,
        num_solver=args.num_solver,
        num_scheme=args.num_scheme,
        seed=args.seed,
    )

    with open(args.output, "w", encoding="utf-8") as f:
        for ex in examples:
            f.write(json.dumps(ex, ensure_ascii=False) + "\n")

    print(f"Wrote {len(examples)} corrupted examples to {args.output}")
    print(f"  CFL violations:         {args.num_cfl}")
    print(f"  Solver inversions:      {args.num_solver}")
    print(f"  Unbounded schemes:      {args.num_scheme}")


if __name__ == "__main__":
    main()
