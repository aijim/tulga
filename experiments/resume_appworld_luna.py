"""Continue the interrupted test split, preserving original evidence and scores."""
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
    base = root / 'results/appworld_luna_20261206'
    prior = json.loads((base / 'full/aggregate.json').read_text())
    tasks = (aw / 'data/datasets/test_normal.txt').read_text().splitlines()
    digest = hashlib.sha256('\n'.join(tasks).encode()).hexdigest()
    if len(tasks) != 168 or len(set(tasks)) != 168 or digest != prior['split_sha256']:
        raise SystemExit('test split does not match the original run')
    if (prior['status'], prior['attempted'], prior['scored']) != ('runner_or_budget_stopped', 4, 3):
        raise SystemExit('unexpected prior campaign status')
    out = base / 'full_continued'
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    files = ['experiments/performance_appworld_runner.py', 'experiments/controlled_recording.py',
             'adapters/appworld/backend.py', 'experiments/resume_appworld_luna.py']
    hashes = {p: hashlib.sha256((root / p).read_bytes()).hexdigest() for p in files}
    state = {'benchmark': 'AppWorld test_normal', 'total': 168, 'scored': prior['scored'],
             'passed': prior['passed'], 'attempted': prior['scored'], 'status': 'running',
             'model': 'gpt-5.6-luna', 'split_sha256': digest, 'source_sha256': hashes,
             'prior_aggregate': str(base / 'full/aggregate.json'),
             'note': 'The interrupted fourth task is retried from its initial state; incomplete model outputs are evaluated at the current world state. No local dollar ceiling.',
             'started_unix': time.time()}
    summary = out / 'aggregate.json'
    _atomic_json(summary, state)
    env = os.environ.copy()
    env.update(APPWORLD_ROOT=str(aw), PYTHONPATH=str(root), TULGA_SETTLE_RESERVATIONS='1')
    if not env.get('OPENAI_API_KEY'):
        state['status'] = 'credential_missing'
        _atomic_json(summary, state)
        return 2
    for task in tasks[prior['scored']:]:
        if any(hashlib.sha256((root / p).read_bytes()).hexdigest() != h for p, h in hashes.items()):
            state['status'] = 'source_changed'
            break
        cmd = [sys.executable, '-m', 'experiments.performance_appworld_runner',
               '--task', task, '--condition', 'R', '--output-dir', str(out),
               '--ledger', str(base / 'ledger.json'), '--model', 'gpt-5.6-luna']
        try:
            with (out / 'runner.log').open('a') as log:
                result = subprocess.run(cmd, env=env, cwd=root, stdout=log,
                                        stderr=subprocess.STDOUT, timeout=1200)
        except subprocess.TimeoutExpired:
            state['status'] = 'task_timeout'
            break
        state['attempted'] += 1
        if result.returncode:
            state['status'] = 'runner_or_provider_stopped'
            break
        record = json.loads((out / (task + '_R.json')).read_text())
        evaluation = record.get('official_evaluation') or {}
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
