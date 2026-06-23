#!/usr/bin/env python3
"""One-shot repair of the broken foam_run_results.json"""
import json, re
from pathlib import Path

fp = Path(__file__).parent / "foam_run_results.json"
text = fp.read_text(encoding="utf-8", errors="replace")

# The multi-line records have a pattern like:
#   "steps_completed": 0\n0,   <-- grep -c bug: "0\n0"
# Fix that first
text = re.sub(r'"steps_completed":\s*(\d+)\s*\n\d+', r'"steps_completed": \1', text)

# Now try parsing directly
try:
    data = json.loads(text)
    print(f"Direct parse after fix: {len(data)} records")
except json.JSONDecodeError as e:
    print(f"Direct parse still failed: {e}")
    # Fallback: extract individual records
    data = []
    # Match both single-line and multi-line JSON objects
    for m in re.finditer(r'\{[^{}]+\}', text, re.DOTALL):
        chunk = m.group()
        try:
            data.append(json.loads(chunk))
        except json.JSONDecodeError:
            # Try stripping log_tail which may have bad escapes
            chunk2 = re.sub(r'"log_tail"\s*:\s*"[^"]*"', '"log_tail": ""', chunk)
            try:
                data.append(json.loads(chunk2))
            except json.JSONDecodeError:
                continue
    print(f"Regex recovery: {len(data)} records")

# Save repaired version
out = fp.parent / "foam_run_results.json"
with open(out, "w") as f:
    json.dump(data, f, indent=2)
print(f"Saved repaired JSON: {len(data)} records -> {out}")

# Quick summary
for r in data:
    case = r.get("case", "?")
    stage = r.get("stage", "?")
    steps = r.get("steps_ok", None)
    conv = r.get("convergence", "")
    print(f"  {case:30s} {stage:6s} steps_ok={str(steps):6s} {conv}")
