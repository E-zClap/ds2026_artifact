import json
from collections import defaultdict

with open("execution_results.json") as f:
    results = json.load(f)

by_exp = defaultdict(lambda: {"total": 0, "parse_ok": 0, "issues": []})
for r in results:
    name = r["case"]
    pid = name.split("_")[0]
    exp = "_".join(name.split("_")[1:])
    by_exp[exp]["total"] += 1
    if r["parse_ok"]:
        by_exp[exp]["parse_ok"] += 1
    else:
        by_exp[exp]["issues"].append((pid, r["parse_issues"]))

print("=== Parse success (extracted cases only) ===")
for exp in ["zs_base", "zs_pacd", "fs_base", "fs_fine"]:
    d = by_exp[exp]
    if d["total"] > 0:
        rate = d["parse_ok"] / d["total"] * 100
        print(f"  {exp:12s}: {d['parse_ok']}/{d['total']} ({rate:.0f}%)")
    else:
        print(f"  {exp:12s}: 0 extracted")

print()
print("=== Full pipeline (extraction + parse) out of 15 prompts ===")
totals = {"zs_base": 15, "zs_pacd": 15, "fs_base": 15, "fs_fine": 15}
for exp in ["zs_base", "zs_pacd", "fs_base", "fs_fine"]:
    d = by_exp[exp]
    total = totals[exp]
    ok = d["parse_ok"]
    rate = ok / total * 100
    not_extracted = total - d["total"]
    brace_fail = d["total"] - d["parse_ok"]
    print(f"  {exp:12s}: {ok}/{total} full-pass ({rate:.0f}%)  [extract-fail={not_extracted}, parse-fail={brace_fail}]")

print()
print("=== Parse failures detail ===")
for exp in ["zs_base", "zs_pacd", "fs_base", "fs_fine"]:
    d = by_exp[exp]
    if d["issues"]:
        for pid, issues in d["issues"]:
            print(f"  {pid}_{exp}: {issues}")

print()
print("=== Per-prompt paired comparison (ZS-Base vs ZS-PACD) ===")
# For each prompt, compare extractability + parse
zs_base_ok = set()
zs_pacd_ok = set()
for r in results:
    name = r["case"]
    pid = name.split("_")[0]
    exp = "_".join(name.split("_")[1:])
    if exp == "zs_base" and r["parse_ok"]:
        zs_base_ok.add(pid)
    elif exp == "zs_pacd" and r["parse_ok"]:
        zs_pacd_ok.add(pid)

all_pids = sorted(set(name.split("_")[0] for name in [r["case"] for r in results]))
print(f"  {'PID':<6s} {'ZS-Base':>10s} {'ZS-PACD':>10s} {'FS-Base':>10s} {'FS-Fine':>10s}")
for pid in sorted(set([name.split("_")[0] for r in results for name in [r["case"]]])):
    row = {"zs_base": "-", "zs_pacd": "-", "fs_base": "-", "fs_fine": "-"}
    for r in results:
        rpid = r["case"].split("_")[0]
        rexp = "_".join(r["case"].split("_")[1:])
        if rpid == pid and rexp in row:
            row[rexp] = "OK" if r["parse_ok"] else "FAIL"
    # Mark not-extracted as N/E
    for exp in row:
        if row[exp] == "-":
            row[exp] = "N/E"
    print(f"  {pid:<6s} {row['zs_base']:>10s} {row['zs_pacd']:>10s} {row['fs_base']:>10s} {row['fs_fine']:>10s}")
