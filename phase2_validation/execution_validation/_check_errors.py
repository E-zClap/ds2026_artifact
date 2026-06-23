import json
data = json.load(open('foam_run_results.json'))
for r in data:
    if r.get('stage') == 'mesh':
        err = r.get('error', '')[:150]
        print(f"{r['case']:30s} {err}")
    elif r.get('stage') == 'run' and r.get('convergence') == 'fatal_error':
        tail = r.get('log_tail', '')[:150]
        print(f"{r['case']:30s} FATAL: {tail}")