import os, sys

base = r"c:\Users\musta\Documents\trn\QSing\okiro\phase2_validation\execution_validation\execution_cases"

# Case 10: p9_fs_base - check all system files for non-ASCII
for fname in ["fvSolution", "fvSchemes", "controlDict"]:
    fpath = os.path.join(base, "p9_fs_base", "system", fname)
    if os.path.exists(fpath):
        d = open(fpath, 'rb').read()
        non_ascii = [(i, b) for i, b in enumerate(d) if b > 127]
        if non_ascii:
            print(f"\n=== {fname}: {len(non_ascii)} non-ASCII bytes ===")
            text = d.decode('utf-8', 'replace')
            for li, line in enumerate(text.splitlines()):
                if any(ord(c) > 127 for c in line):
                    print(f"  Line {li+1}: {repr(line)}")
        else:
            print(f"{fname}: all ASCII")

# Brace counting for EOF cases
print("\n\n=== BRACE COUNTING ===")
for case in ["p31_fs_base", "p43_fs_base", "p44_fs_fine"]:
    print(f"\n--- {case} ---")
    for fname in ["fvSchemes", "fvSolution", "controlDict"]:
        fpath = os.path.join(base, case, "system", fname)
        if os.path.exists(fpath):
            text = open(fpath, 'r', encoding='utf-8', errors='replace').read()
            opens = text.count('{')
            closes = text.count('}')
            status = "BALANCED" if opens == closes else f"UNBALANCED ({opens} open, {closes} close, diff={opens-closes})"
            print(f"  {fname}: {{ = {opens}, }} = {closes} => {status}")
