"""
Tokenizer Compatibility Check for PACD Model Pairs.

Verifies that each model pair in the study shares an identical tokenizer
(required for Physics-Aware Contrastive Decoding).

Usage:
    python check_tokenizer_compat.py [--pair llama|qwen_coder|qwen_general]

Outputs:
    tokenizer_compat_report.json   – per-pair results
    Prints PASS / FAIL for each pair
"""

import argparse
import json
import sys
from pathlib import Path

try:
    from transformers import AutoTokenizer
except ImportError:
    sys.exit("transformers library not installed. pip install transformers")

# Add parent path so we can import study_config
sys.path.insert(0, str(Path(__file__).resolve().parent))
from study_config import MODEL_PAIRS

# Same test strings as the runtime check in generate_openfoam.py
TEST_STRINGS = [
    "deltaT", "GAMG", "linearUpwind", "0.005", "{",
    "turbulentIntensityKineticEnergyInlet",
    "fixedValue", "uniform", "kOmegaSST", "alpha.water",
    "adjustTimeStep", "fvSchemes", "SIMPLE", "PIMPLE",
]


def check_pair(pair_name: str, cache_dir: str = None) -> dict:
    """Check tokenizer compatibility for one model pair."""
    mp = MODEL_PAIRS[pair_name]
    result = {
        "pair": pair_name,
        "expert": mp.expert,
        "amateur": mp.amateur,
        "vocab_match": False,
        "encoding_match": True,
        "mismatched_tokens": [],
        "compatible": False,
        "expert_vocab_size": None,
        "amateur_vocab_size": None,
    }

    print(f"\n{'='*60}")
    print(f"Checking: {pair_name}")
    print(f"  Expert:  {mp.expert}")
    print(f"  Amateur: {mp.amateur}")

    expert_tok = AutoTokenizer.from_pretrained(mp.expert, cache_dir=cache_dir)
    amateur_tok = AutoTokenizer.from_pretrained(mp.amateur, cache_dir=cache_dir)

    result["expert_vocab_size"] = expert_tok.vocab_size
    result["amateur_vocab_size"] = amateur_tok.vocab_size

    # Check 1: vocab size
    if expert_tok.vocab_size != amateur_tok.vocab_size:
        print(f"  FAIL: vocab size mismatch ({expert_tok.vocab_size} vs {amateur_tok.vocab_size})")
        result["vocab_match"] = False
        result["compatible"] = False
        return result
    result["vocab_match"] = True
    print(f"  Vocab size: {expert_tok.vocab_size} (match)")

    # Check 2: encode identical strings
    for s in TEST_STRINGS:
        exp_ids = expert_tok.encode(s, add_special_tokens=False)
        ama_ids = amateur_tok.encode(s, add_special_tokens=False)
        if exp_ids != ama_ids:
            result["encoding_match"] = False
            result["mismatched_tokens"].append({
                "string": s,
                "expert_ids": exp_ids,
                "amateur_ids": ama_ids,
            })
            print(f"  FAIL: '{s}' → expert {exp_ids} != amateur {ama_ids}")

    result["compatible"] = result["vocab_match"] and result["encoding_match"]
    status = "PASS" if result["compatible"] else "FAIL"
    print(f"  Result: {status}")
    return result


def main():
    parser = argparse.ArgumentParser(description="Check tokenizer compatibility for PACD pairs")
    parser.add_argument("--pair", type=str, default=None,
                        help="Check only this pair (default: all)")
    parser.add_argument("--cache-dir", type=str, default=None,
                        help="HuggingFace cache directory")
    args = parser.parse_args()

    pairs_to_check = [args.pair] if args.pair else list(MODEL_PAIRS.keys())
    results = {}

    for pname in pairs_to_check:
        if pname not in MODEL_PAIRS:
            print(f"Unknown pair: {pname}. Available: {list(MODEL_PAIRS.keys())}")
            continue
        results[pname] = check_pair(pname, cache_dir=args.cache_dir)

    # Write report
    report_path = Path(__file__).resolve().parent / "tokenizer_compat_report.json"
    with open(report_path, "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nReport saved to {report_path}")

    # Summary
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    all_pass = True
    for pname, res in results.items():
        status = "PASS ✓" if res["compatible"] else "FAIL ✗"
        if not res["compatible"]:
            all_pass = False
        print(f"  {pname:20s} {status}")
        if not res["compatible"]:
            print(f"    → PACD will be SKIPPED for {pname}. Only base decoding will run.")

    if not all_pass:
        print("\nAction: Update study_config.py → set pacd_compatible=False for failed pairs.")

    sys.exit(0 if all_pass else 1)


if __name__ == "__main__":
    main()
