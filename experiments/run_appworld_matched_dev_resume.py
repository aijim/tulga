"""Matched, sequential AppWorld development comparison with one budget ablation."""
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
    tasks = [line for line in (aw / 'data/datasets/dev.txt').read_text().splitlines() if line.endswith('_1')][:6]
    if len(tasks) != 6 or len({t.split('_')[0] for t in tasks}) != 6:
        raise ValueError('expected six distinct development scenarios')
    prior_out = root / 'results/appworld_matched_dev_20261207'
    prior = json.loads((prior_out / 'aggregate.json').read_text())
    if prior['status'] != 'running' or prior['completed_runs'] != 6:
        raise ValueError('unexpected interrupted campaign state')
    out = root / 'results/appworld_matched_dev_20261207_continued'
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    source = ['experiments/performance_appworld_runner.py', 'experiments/controlled_recording.py',
              'experiments/run_appworld_matched_dev_resume.py', 'adapters/appworld/backend.py',
              'runtime/unified/reactive.py', 'runtime/unified/reactive_mapping.py']
    hashes = {p: hashlib.sha256((root / p).read_bytes()).hexdigest() for p in source}
    schedule = []
    for budget in (15, 30):
        for index, task in enumerate(tasks):
            for condition in (('R', 'H') if index % 2 == 0 else ('H', 'R')):
                schedule.append({'task': task, 'condition': condition, 'budget': budget})
    manifest = {'dataset': 'dev', 'tasks': tasks, 'model': 'gpt-5.6-luna', 'reasoning_effort': 'medium',
                'budgets': [15, 30], 'world_interactions_cap': 60, 'max_output_tokens': 2048,
                'conditions': {'R': 'Tulga reactive state and history', 'H': 'conventional full-history loop'},
                'ordering': schedule, 'source_sha256': hashes,
                'note': 'Same API and arithmetic catalog, model, task, constraints, and decision budget. Prompt/history and action handling differ. One trial per cell. Unbounded local spending; provider limits apply.',
                'benchmark_commit': '42b5bcf3cd334fee33f0c37c02070a9f5807add5', 'data_version': '0.2.0'}
    _atomic_json(out / 'manifest.json', manifest)
    summary = {'status': 'running', 'completed_runs': 6, 'total_runs': len(schedule), 'runs': list(prior['runs']), 'started_unix': time.time(), 'prior_aggregate': str(prior_out / 'aggregate.json'), 'retry_note': 'Unfinished seventh run retried from its initial state; original evidence retained.'}
    def save(): _atomic_json(out / 'aggregate.json', summary)
    save()
    env = os.environ.copy()
    env.update(APPWORLD_ROOT=str(aw), PYTHONPATH=str(root), TULGA_SETTLE_RESERVATIONS='1')
    if not env.get('OPENAI_API_KEY'):
        summary['status'] = 'credential_missing'; save(); return 2
    for item in schedule[6:]:
        if any(hashlib.sha256((root / p).read_bytes()).hexdigest() != h for p, h in hashes.items()):
            summary['status'] = 'source_changed'; break
        task, cond, budget = item['task'], item['condition'], item['budget']
        run_dir = out / ('budget_' + str(budget)) / cond
        run_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        cmd = [sys.executable, '-m', 'experiments.performance_appworld_runner', '--task', task,
               '--condition', cond, '--output-dir', str(run_dir), '--ledger', str(prior_out / 'ledger.json'),
               '--model', 'gpt-5.6-luna', '--decision-budget', str(budget),
               '--experiment-prefix', 'matched-dev-20261207-retry-b' + str(budget)]
        try:
            with (out / 'runner.log').open('a') as log:
                result = subprocess.run(cmd, env=env, cwd=root, stdout=log, stderr=subprocess.STDOUT, timeout=1800)
        except subprocess.TimeoutExpired:
            summary['status'] = 'task_timeout'; break
        if result.returncode:
            summary['status'] = 'runner_or_provider_stopped'; break
        record = json.loads((run_dir / (task + '_' + cond + '.json')).read_text())
        evaluation = record.get('official_evaluation') or {}
        if type(evaluation.get('success')) is not bool:
            summary['status'] = 'evaluation_missing'; break
        inf = json.loads((run_dir / (task + '_' + cond + '_inferences.json')).read_text())
        usage = [x.get('response_snapshot', {}).get('usage') for x in inf if x.get('status') == 'completed']
        usage = [x for x in usage if isinstance(x, dict)]
        summary['runs'].append({**item, 'success': evaluation['success'], 'status': record['status'],
                                'incomplete_response': bool(record.get('incomplete_model_response')),
                                'decisions': len(inf), 'usage_records': len(usage),
                                'input_tokens': sum(u.get('input_tokens', 0) for u in usage),
                                'output_tokens': sum(u.get('output_tokens', 0) for u in usage),
                                'world_interactions': record.get('world_interactions'),
                                'seconds': record.get('elapsed_seconds')})
        summary['completed_runs'] += 1
        save()
        if cond == ('H' if schedule[summary['completed_runs']-2]['condition'] == 'R' else 'R') and summary['completed_runs'] % 2 == 0:
            other = 'H' if cond == 'R' else 'R'
            def initial_catalog(which):
                f = out / ('budget_' + str(budget)) / which / (task + '_' + which + '_inferences.json')
                prompt = json.loads(json.loads(f.read_text())[0]['request_snapshot']['prompt'])
                return prompt['goal'], prompt['constraints'], prompt['available_actions']
            if initial_catalog(cond) != initial_catalog(other):
                summary['status'] = 'matching_check_failed'; break
    else:
        summary['status'] = 'completed'
    summary['ended_unix'] = time.time(); save()
    print(json.dumps(summary), flush=True)
    return 0 if summary['status'] == 'completed' else 2


if __name__ == '__main__':
    raise SystemExit(main())
