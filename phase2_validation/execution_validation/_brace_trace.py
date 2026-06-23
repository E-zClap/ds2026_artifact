import sys

fpath = r"c:\Users\musta\Documents\trn\QSing\okiro\phase2_validation\execution_validation\execution_cases\p43_fs_base\system\fvSolution"
lines = open(fpath).readlines()
depth = 0
for i, line in enumerate(lines):
    o = line.count('{')
    c = line.count('}')
    new_depth = depth + o - c
    if o or c:
        print(f"L{i+1:3d} depth {depth:+d} -> {new_depth:+d}  {line.rstrip()}")
    depth = new_depth
print(f"\nFinal depth: {depth}")
