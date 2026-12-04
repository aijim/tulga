"""Summarize completed broader runs without copying sensitive trajectories."""
import ast
import json
from pathlib import Path

root = Path('results/workplace_autonomous_broader_v1')
source = Path('experiments/report_workplace_autonomous.py')
tree = ast.parse(source.read_text())
# Reuse the metric function without executing the older report's top-level writes.
tree.body = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef))]
namespace = {}
exec(compile(tree, str(source), 'exec'), namespace)
rows = []
for task in ('interviewer', 'budget', 'attendance'):
    for mode in ('history', 'skill'):
        directory = root / task / mode
        if not (directory / 'evaluation.json').exists():
            continue
        row = namespace['summarize'](mode, directory)
        row['task'] = task
        rows.append(row)
root.joinpath('metrics.json').write_text(json.dumps(rows, indent=2) + '\n')
names = {'interviewer': 'hr-pick-interviewer-2', 'budget': 'admin-check-employees-budget-and-reply',
         'attendance': 'hr-check-attendance-multiple-days-department-with-chat'}
lines = ['# Broader autonomous workplace evaluation', '',
         'These are single official-task runs on fresh containers, with Sol medium and an 18-call agent budget. '
         'The frozen pre-SDK source and its manifest are in `results/workplace_autonomous_comparison/`; '
         'these runs are separate from the SDK infrastructure regression. NPCs use GPT-4.1-mini, '
         'and simulator and evaluator usage is excluded. NPC replies vary across runs. The interviewer '
         'task was previously explored; the budget and attendance tasks had not been used in earlier evaluations.', '',
         '| Task | Condition | Official | Runtime status | Calls | Input | Output | Reasoning | Elapsed s | Errors | Agent cost estimate |',
         '|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|']
pending = [(names[task], mode) for task in names for mode in ('history', 'skill')
           if not any(r['task'] == task and r['mode'] == mode for r in rows)]
for r in rows:
    score = r['score']; cost = (r['input'] * 2 + r['output'] * 10) / 1_000_000
    lines.append(f"| {names[r['task']]} | {r['mode']} | {score['result']}/{score['total']} | {r['status']} | {r['calls']} | {r['input']:,} | {r['output']:,} | {r['reasoning']:,} | {r['latency']} | {r['errors']} | ${cost:.4f} |")
lines += ['', 'Cost estimates assume $2/M input and $10/M output and exclude setup, simulator, evaluator and possible provider cache effects. '
          'Output includes billed reasoning tokens where reported. Durations exclude environment initialization and evaluation. '
          'The history baseline has equivalent underlying workplace services and high-level messaging helpers, but runs requests sequentially; '
          'the skill agent exposes additional reusable skill contracts and its own asynchronous scheduler. '
          'They are not identical execution interfaces. One host authentication/provisioning step per run is recorded; '
          'initialization and simulator operations are not included as agent calls. Scores and runtime status measure different things.', '',
          'Executed skills, planning/interpretation call purposes, action/poll counts and missing usage fields are available in the '
          'ignored `results/workplace_autonomous_broader_v1/metrics.json` and sanitized trajectories. '
          'Workplace snapshots may contain secrets and are access-restricted but unencrypted.', '',
          'In the interviewer skill run a request exceeded the clarification limit and the root remained active. '
          'The history run stopped after finding an agreeable candidate, while the evaluator also checks contact with all candidates. '
          'In the budget skill run the planner used an unsupported free-form type and a catalog download failed with HTTP 401; '
          'the root remained active. The attendance skill run also received HTTP 401 while downloading a file and remained active. '
          'These are observed errors, not a complete causal account of every failed checkpoint. '
          'Official checkpoint results are not independent verification of substantive output; no such verification is claimed here.', '',
          'These cases do not cover the entire requested range of document generation, numerical aggregation and controlled '
          'unexpected-failure recovery. More previously unused tasks and live recovery tests are needed before generalizing.']
if pending:
    lines += ['', 'Results unavailable or still running: ' + ', '.join(f'{task} ({mode})' for task, mode in pending) + '.']
Path('BROAD_WORKPLACE_AUTONOMOUS_EVALUATION.md').write_text('\n'.join(lines) + '\n')
print(json.dumps(rows, indent=2))
