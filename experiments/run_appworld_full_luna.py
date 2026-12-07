"""Sequential AppWorld test split runner; only aggregate results are surfaced."""
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from experiments.controlled_recording import _atomic_json


def main():
    root = Path(__file__).resolve().parents[1]
    aw = Path('/tmp/tulga-cross-appworld')
    out = root / 'results/appworld_luna_20261206/full'
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    ledger = root / 'results/appworld_luna_20261206/ledger.json'
    tasks = (aw / 'data/datasets/test_normal.txt').read_text().splitlines()
    if len(tasks) != 168 or len(set(tasks)) != 168:
        raise SystemExit('unexpected test split size or duplicate task IDs')
    source_files = ['experiments/performance_appworld_runner.py',
                    'experiments/controlled_recording.py',
                    'adapters/appworld/backend.py']
    hashes = {p: hashlib.sha256((root / p).read_bytes()).hexdigest() for p in source_files}
    state = {'benchmark': 'AppWorld test_normal', 'total': len(tasks),
             'attempted': 0, 'scored': 0, 'passed': 0, 'status': 'running',
             'model': 'gpt-5.6-luna', 'source_sha256': hashes,
             'split_sha256': hashlib.sha256('\n'.join(tasks).encode()).hexdigest(),
             'started_unix': time.time()}
    summary = out / 'aggregate.json'
    _atomic_json(summary, state)
    env = os.environ.copy()
    env.update(APPWORLD_ROOT=str(aw), PYTHONPATH=str(root), TULGA_SETTLE_RESERVATIONS='1')
    if not env.get('OPENAI_API_KEY'):
        raise SystemExit('API credential unavailable')
    for task in tasks:
        if any(hashlib.sha256((root / p).read_bytes()).hexdigest() != h for p, h in hashes.items()):
            state['status'] = 'source_changed'
            break
        cmd = [sys.executable, '-m', 'experiments.performance_appworld_runner',
               '--task', task, '--condition', 'R', '--output-dir', str(out),
               '--ledger', str(ledger), '--batch-budget', '75', '--run-budget', '4',
               '--model', 'gpt-5.6-luna']
        try:
            with (out / 'runner.log').open('a') as log:
                result = subprocess.run(cmd, env=env, cwd=root, stdout=log,
                                        stderr=subprocess.STDOUT, timeout=1200)
        except subprocess.TimeoutExpired:
            state['status'] = 'task_timeout'
            break
        state['attempted'] += 1
        if result.returncode:
            state['status'] = 'runner_or_budget_stopped'
            break
        result_path = out / (task + '_R.json')
        result_data = json.loads(result_path.read_text())
        evaluation = result_data.get('official_evaluation') or {}
        if type(evaluation.get('success')) is not bool:
            state['status'] = 'evaluation_missing'
            break
        state['scored'] += 1
        state['passed'] += int(evaluation['success'])
        _atomic_json(summary, state)
    else:
        state['status'] = 'completed'
    state['ended_unix'] = time.time()
    _atomic_json(summary, state)
    print(json.dumps(state), flush=True)
    return 0 if state['status'] == 'completed' else 2


if __name__ == '__main__':
    raise SystemExit(main())
