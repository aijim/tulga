"""Rerun the six matched-comparison development scenarios after lifecycle fix."""
import hashlib
import json
import os
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

from experiments.controlled_recording import _atomic_json


def main():
    root = Path(__file__).resolve().parents[1]
    aw = Path('/tmp/tulga-cross-appworld')
    revision = subprocess.check_output(['git', '-C', str(aw), 'rev-parse', 'HEAD'], text=True).strip()
    data_version = (aw / 'data/version.txt').read_text().strip()
    if revision != '42b5bcf3cd334fee33f0c37c02070a9f5807add5' or data_version != '0.2.0':
        raise ValueError('AppWorld checkout or data version changed')
    previous = json.loads((root / 'results/appworld_matched_dev_20261207/manifest.json').read_text())
    tasks = previous['tasks']
    if len(tasks) != 6 or len(set(tasks)) != 6:
        raise ValueError('expected six distinct development tasks')
    available = set((aw / 'data/datasets/dev.txt').read_text().splitlines())
    if not set(tasks) <= available:
        raise ValueError('selected tasks are not all in the pinned development split')
    out = root / 'results/appworld_completion_rerun_20261207'
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    paths = [root / 'experiments/performance_appworld_runner.py', root / 'experiments/controlled_recording.py',
             root / 'experiments/run_appworld_completion_rerun.py', root / 'adapters/appworld/backend.py',
             root / 'adapters/appworld/completion.py', root / 'adapters/workplace/browser_backend.py']
    for directory in ('agent', 'tulga', 'runtime'):
        paths.extend((root / directory).rglob('*.py'))
    paths = sorted(set(paths))
    hashes = {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
    manifest = {'benchmark': 'AppWorld development split', 'tasks': tasks,
                'benchmark_commit': revision, 'data_version': data_version,
                'model': 'gpt-5.6-luna', 'reasoning_effort': 'medium',
                'agent': 'Tulga reactive', 'interface': 'native', 'compact_references': True,
                'decision_budget': 60, 'world_interaction_limit': 60, 'max_output_tokens': 4096,
                'termination': 'first successful AppWorld submission ends local execution; official evaluator scores result',
                'source_sha256': hashes, 'local_dollar_limit': None,
                'comparison_note': 'One new trial per previously selected development task. Native interface, compact references, 60 decisions and output cap differ from the earlier matched 15/30-decision comparison.'}
    _atomic_json(out / 'manifest.json', manifest)
    summary = {'status': 'running', 'total': len(tasks), 'attempted': 0, 'scored': 0,
               'passed': 0, 'runs': [], 'started_unix': time.time()}
    def save(): _atomic_json(out / 'aggregate.json', summary)
    save()
    env = os.environ.copy()
    env.update(APPWORLD_ROOT=str(aw), PYTHONPATH=str(root), TULGA_SETTLE_RESERVATIONS='1')
    if not env.get('OPENAI_API_KEY'):
        summary['status'] = 'credential_missing'; save(); return 2
    for task in tasks:
        if any(hashlib.sha256((root / p).read_bytes()).hexdigest() != digest for p, digest in hashes.items()):
            summary['status'] = 'source_changed'; break
        summary['current_task'] = task; save()
        cmd = [sys.executable, '-m', 'experiments.performance_appworld_runner',
               '--task', task, '--condition', 'R', '--output-dir', str(out / 'tasks'),
               '--ledger', str(out / 'ledger.json'), '--model', 'gpt-5.6-luna',
               '--decision-budget', '60', '--max-output-tokens', '4096',
               '--interface', 'native', '--compact-references',
               '--experiment-prefix', 'appworld-completion-rerun-20261207']
        try:
            with (out / 'runner.log').open('a') as log:
                result = subprocess.run(cmd, env=env, cwd=root, stdout=log, stderr=subprocess.STDOUT, timeout=2400)
        except subprocess.TimeoutExpired:
            summary['status'] = 'task_timeout'; break
        summary['attempted'] += 1
        result_path = out / 'tasks' / (task + '_R.json')
        if result.returncode or not result_path.exists():
            summary['status'] = 'runner_or_provider_stopped'; break
        record = json.loads(result_path.read_text())
        evaluation = record.get('official_evaluation') or {}
        if type(evaluation.get('success')) is not bool:
            summary['status'] = 'evaluation_missing'; break
        calls = json.loads((out / 'tasks' / (task + '_R_inferences.json')).read_text())
        usage = [x.get('response_snapshot', {}).get('usage') or {} for x in calls if x.get('status') == 'completed']
        history = record.get('runtime_snapshot', {}).get('agent_state', {}).get('__flat_reactive__', {}).get('task', {}).get('history', [])
        counts = Counter(entry.get('action') for entry in history if entry.get('action'))
        item = {'task': task, 'official_success': evaluation['success'],
                'checks_passed': len(evaluation.get('passes') or []), 'checks_total': evaluation.get('num_tests'),
                'local_status': record.get('status'), 'world_completed': record.get('world_completed'),
                'termination_reason': record.get('termination_reason'), 'incomplete_response': bool(record.get('incomplete_model_response')),
                'decisions': len(calls), 'world_interactions': record.get('world_interactions'),
                'completion_actions': counts.get('supervisor__complete_task', 0),
                'input_tokens': sum(x.get('input_tokens', 0) for x in usage),
                'cached_input_tokens': sum((x.get('input_tokens_details') or {}).get('cached_tokens', 0) for x in usage),
                'output_tokens': sum(x.get('output_tokens', 0) for x in usage),
                'seconds': record.get('elapsed_seconds')}
        summary['runs'].append(item)
        summary['scored'] += 1
        summary['passed'] += int(evaluation['success'])
        save()
    else:
        summary['status'] = 'completed'
    summary.pop('current_task', None)
    summary['ended_unix'] = time.time(); save()
    print(json.dumps(summary), flush=True)
    return 0 if summary['status'] == 'completed' else 2


if __name__ == '__main__':
    raise SystemExit(main())
