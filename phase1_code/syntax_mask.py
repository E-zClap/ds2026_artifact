"""
Syntax Masking for Physics-Aware Contrastive Decoding.

Builds a token-level whitelist of OpenFOAM physical keywords so that the
contrastive penalty is applied ONLY to tokens representing solver algorithms,
discretization schemes, control variables, and numeric values.  All structural
formatting tokens (braces, semicolons, headers) bypass the penalty entirely,
preventing Syntactic Collapse.
"""

from typing import Set, List
import torch

# ---------------------------------------------------------------------------
# Physical keyword sets  (OpenFOAM-specific)
# ---------------------------------------------------------------------------

SOLVER_KEYWORDS: List[str] = [
    # Linear solvers
    "GAMG", "PCG", "PBiCGStab", "PBiCG", "smoothSolver",
    "ICCG", "biCGStab",
    # Preconditioners
    "DIC", "DILU", "diagonal", "none",
    # Smoothers
    "GaussSeidel", "symGaussSeidel", "DICGaussSeidel",
    # Agglomerators
    "faceAreaPair", "algebraicPair",
    # Solver sub-settings
    "nPreSweeps", "nPostSweeps", "nFinestSweeps",
    "cacheAgglomeration", "mergeLevels",
    "nCellsInCoarsestLevel",
]

SCHEME_KEYWORDS: List[str] = [
    # Divergence scheme components
    "Gauss", "linear", "upwind", "linearUpwind",
    "limitedLinear", "vanLeer", "vanAlbada",
    "LUST", "MUSCL", "Minmod", "SuperBee",
    "QUICK", "SFCD", "filteredLinear",
    "bounded", "unbounded",
    "cellLimited", "faceLimited",
    # Gradient schemes
    "leastSquares", "pointLinear", "fourth",
    # Laplacian scheme components
    "corrected", "uncorrected", "limited", "orthogonal",
    # Interpolation
    "skewCorrected",
    # Time schemes
    "Euler", "backward", "CrankNicolson", "steadyState",
    "localEuler",
]

CONTROL_KEYWORDS: List[str] = [
    # controlDict variables
    "deltaT", "maxDeltaT", "maxCo", "maxAlphaCo",
    "adjustTimeStep", "endTime", "writeInterval",
    "writeControl", "purgeWrite",
    # fvSolution controls
    "nCorrectors", "nNonOrthogonalCorrectors",
    "nOuterCorrectors", "pRefCell", "pRefValue",
    "tolerance", "relTol", "maxIter",
    "consistent", "momentumPredictor",
    # Turbulence model names
    "kOmegaSST", "kEpsilon", "realizableKE",
    "SpalartAllmaras", "LES", "RAS",
    "laminar",
]

FIELD_KEYWORDS: List[str] = [
    # Commonly solved fields
    "p", "U", "k", "omega", "epsilon", "nut", "nuTilda",
    "p_rgh", "T", "alphat", "phi",
]

BOUNDARY_KEYWORDS: List[str] = [
    # Boundary condition types
    "fixedValue", "zeroGradient", "noSlip",
    "inletOutlet", "pressureInletOutletVelocity",
    "fixedFluxPressure", "totalPressure",
    "turbulentIntensityKineticEnergyInlet",
    "turbulentMixingLengthDissipationRateInlet",
    "nutUSpaldingWallFunction", "kqRWallFunction",
    "omegaWallFunction", "epsilonWallFunction",
    "symmetryPlane", "symmetry", "empty", "wedge",
    "cyclicAMI", "cyclic",
    "calculated", "uniform",
]

APPLICATION_KEYWORDS: List[str] = [
    "simpleFoam", "pisoFoam", "pimpleFoam", "icoFoam",
    "interFoam", "rhoSimpleFoam", "rhoPimpleFoam",
    "buoyantSimpleFoam", "buoyantPimpleFoam",
    "potentialFoam", "laplacianFoam",
    "sonicFoam", "rhoCentralFoam",
]

# Combine all physical keywords
ALL_PHYSICAL_KEYWORDS: List[str] = (
    SOLVER_KEYWORDS
    + SCHEME_KEYWORDS
    + CONTROL_KEYWORDS
    + FIELD_KEYWORDS
    + BOUNDARY_KEYWORDS
    + APPLICATION_KEYWORDS
)

# Numeric characters whose tokens should also receive the penalty
NUMERIC_CHARS: List[str] = list("0123456789")


def build_physical_token_ids(tokenizer) -> Set[int]:
    """
    Given a tokenizer, return the set of token IDs that correspond to
    OpenFOAM physical keywords and numeric values.

    The contrastive penalty will be applied ONLY to these token IDs.
    All other tokens (structural braces, semicolons, headers, whitespace)
    are left untouched.
    """
    target_ids: Set[int] = set()

    for keyword in ALL_PHYSICAL_KEYWORDS:
        # Tokenize keyword in isolation (no special tokens)
        ids = tokenizer.encode(keyword, add_special_tokens=False)
        target_ids.update(ids)
        # Also tokenize with a leading space (common in BPE)
        ids_spaced = tokenizer.encode(f" {keyword}", add_special_tokens=False)
        target_ids.update(ids_spaced)

    # Add individual numeric character tokens
    for ch in NUMERIC_CHARS:
        ids = tokenizer.encode(ch, add_special_tokens=False)
        target_ids.update(ids)
        ids_spaced = tokenizer.encode(f" {ch}", add_special_tokens=False)
        target_ids.update(ids_spaced)

    # Also add common numeric sub-patterns
    for pattern in ["0.", "1e", "1E", ".0", "e-", "E-", "e+", "E+"]:
        ids = tokenizer.encode(pattern, add_special_tokens=False)
        target_ids.update(ids)

    return target_ids


def build_syntax_mask_tensor(
    tokenizer, vocab_size: int, device: torch.device
) -> torch.Tensor:
    """
    Build a boolean tensor of shape [vocab_size] where True means
    the token IS a physical keyword token (and should receive the
    contrastive penalty).  False means it's a structural/formatting
    token that should be left untouched.
    """
    physical_ids = build_physical_token_ids(tokenizer)
    mask = torch.zeros(vocab_size, dtype=torch.bool, device=device)
    valid_ids = [i for i in physical_ids if 0 <= i < vocab_size]
    if valid_ids:
        mask[valid_ids] = True
    return mask
