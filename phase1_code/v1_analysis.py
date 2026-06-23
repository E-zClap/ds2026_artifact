"""Get v1 per-alpha + per-tier for all experiments with complete coverage."""
import json, statistics

with open('prompts.jsonl', encoding='utf-8') as f:
    prompts = [json.loads(l) for l in f]
n = len(prompts)

tiers = {}
for i, p in enumerate(prompts):
    tiers.setdefault(p['difficulty'], []).append(i)

tier_order = ['easy','medium','hard','new','extreme1','extreme2','extreme3',
              'extreme4','extreme5','extreme6','extreme7']

def load_v1(dirname):
    with open('results/%s/evaluation.json' % dirname, encoding='utf-8') as f:
        return json.load(f)

def build_v1(edata):
    t = {}
    for e in edata:
        pid = "p%d" % e['prompt_index']
        alpha = e['alpha']
        sc = e['score']
        if isinstance(sc, dict):
            score = sc['score_pct']
        else:
            score = sc
        t.setdefault(pid, {})[alpha] = score
    return t

zsb = build_v1(load_v1('zeroshot_baseline'))
zsp = build_v1(load_v1('zeroshot_pacd'))
fsb = build_v1(load_v1('fewshot_baseline'))
fsp = build_v1(load_v1('fewshot_pacd'))
fsf = build_v1(load_v1('fewshot_pacd_fine'))

alphas_zs = sorted(set(a for pid in zsp for a in zsp[pid]))
base_scores_zs = [list(zsb["p%d" % i].values())[0] for i in range(n)]
zs_base_avg = statistics.mean(base_scores_zs)

print('=== V1 ZS-PACD Per-Alpha ===')
print('ZS-Base: %.1f%%' % zs_base_avg)
for a in alphas_zs:
    scores = [zsp["p%d" % i][a] for i in range(n)]
    avg = statistics.mean(scores)
    print('  a=%.2f: %.1f%% (%+.1fpp) n=%d' % (a, avg, avg - zs_base_avg, len(scores)))

print('\n=== V1 ZS Win/Tie/Loss ===')
for a in alphas_zs:
    w = t_ = l = 0
    for i in range(n):
        base = list(zsb["p%d" % i].values())[0]
        pacd = zsp["p%d" % i][a]
        if pacd > base: w += 1
        elif pacd == base: t_ += 1
        else: l += 1
    print('  a=%.2f: %dW / %dT / %dL' % (a, w, t_, l))

oracle_scores = [max(zsp["p%d" % i].values()) for i in range(n)]
print('\nOracle (best a/prompt): %.1f%%' % statistics.mean(oracle_scores))

print('\n=== V1 ZS Per-Tier ===')
for tier in tier_order:
    if tier not in tiers: continue
    pids = tiers[tier]
    bscores = [list(zsb["p%d" % i].values())[0] for i in pids]
    bavg = statistics.mean(bscores)
    row = '%-12s n=%d Base=%.1f' % (tier, len(pids), bavg)
    best_d = -999
    for a in alphas_zs:
        scores = [zsp["p%d" % i][a] for i in pids]
        avg = statistics.mean(scores)
        d = avg - bavg
        if d > best_d: best_d = d
        row += '  a%.2f=%.1f' % (a, avg)
    row += '  BestD=%+.1fpp' % best_d
    print(row)

# FS
fs_base_avg = statistics.mean([list(fsb["p%d" % i].values())[0] for i in range(n)])
alphas_fs = sorted(set(a for pid in fsp for a in fsp[pid]))
alphas_ff = sorted(set(a for pid in fsf for a in fsf[pid]))

print('\n=== V1 FS-PACD Per-Alpha ===')
print('FS-Base: %.1f%%' % fs_base_avg)
for a in alphas_fs:
    scores = [fsp["p%d" % i][a] for i in range(n)]
    avg = statistics.mean(scores)
    print('  PACD a=%.2f: %.1f%% (%+.1fpp)' % (a, avg, avg - fs_base_avg))
for a in alphas_ff:
    scores = [fsf["p%d" % i][a] for i in range(n)]
    avg = statistics.mean(scores)
    print('  Fine a=%.2f: %.1f%% (%+.1fpp)' % (a, avg, avg - fs_base_avg))

print('\n=== V1 FS Per-Tier PACD ===')
for tier in tier_order:
    if tier not in tiers: continue
    pids = tiers[tier]
    bscores = [list(fsb["p%d" % i].values())[0] for i in pids]
    bavg = statistics.mean(bscores)
    row = '%-12s n=%d Base=%.1f' % (tier, len(pids), bavg)
    best_d = -999
    for a in alphas_fs:
        scores = [fsp["p%d" % i][a] for i in pids]
        avg = statistics.mean(scores)
        d = avg - bavg
        if d > best_d: best_d = d
        row += '  a%.2f=%.1f' % (a, avg)
    row += '  BestD=%+.1fpp' % best_d
    print(row)

# Win/Loss FS
print('\n=== V1 FS Win/Tie/Loss ===')
for a in alphas_fs:
    w = t_ = l = 0
    for i in range(n):
        base = list(fsb["p%d" % i].values())[0]
        pacd = fsp["p%d" % i][a]
        if pacd > base: w += 1
        elif pacd == base: t_ += 1
        else: l += 1
    print('  PACD a=%.2f: %dW / %dT / %dL' % (a, w, t_, l))
for a in alphas_ff:
    w = t_ = l = 0
    for i in range(n):
        base = list(fsb["p%d" % i].values())[0]
        pacd = fsf["p%d" % i][a]
        if pacd > base: w += 1
        elif pacd == base: t_ += 1
        else: l += 1
    print('  Fine a=%.2f: %dW / %dT / %dL' % (a, w, t_, l))

# Per-solver
print('\n=== V1 Per-Solver ===')
solver_data = {}
for i in range(n):
    pid = "p%d" % i
    solver = prompts[i]['expected_application']
    zb = list(zsb[pid].values())[0]
    fb = list(fsb[pid].values())[0]
    zp70 = zsp[pid].get(0.7, 0)
    zpo = max(zsp[pid].values())
    fp10 = fsp[pid].get(0.1, 0)
    solver_data.setdefault(solver, []).append((zb, zp70, zpo, fb, fp10))

print('%-35s %3s %6s %7s %6s %6s %7s' % ('Solver','n','ZS-B','ZS-P70','ZS-Or','FS-B','FS-P10'))
for solver in sorted(solver_data.keys()):
    rows = solver_data[solver]
    ns = len(rows)
    avgs = [statistics.mean(col) for col in zip(*rows)]
    print('%-35s %3d %5.1f%% %6.1f%% %5.1f%% %5.1f%% %6.1f%%' % (solver, ns, avgs[0], avgs[1], avgs[2], avgs[3], avgs[4]))
