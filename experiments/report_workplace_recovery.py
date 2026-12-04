"""Report official recovery retests without copying operational snapshots."""
import ast
import json
from pathlib import Path

source=Path('experiments/report_workplace_autonomous.py')
tree=ast.parse(source.read_text())
tree.body=[n for n in tree.body if isinstance(n,(ast.Import,ast.ImportFrom,ast.FunctionDef))]
namespace={};exec(compile(tree,str(source),'exec'),namespace)
root=Path('results/workplace_recovery_v1');rows=[]
for task in ('interviewer','budget','attendance'):
    path=root/task/'skill'
    if not (path/'evaluation.json').exists():continue
    row=namespace['summarize']('skill',path);row['task']=task;rows.append(row)
root.joinpath('metrics.json').write_text(json.dumps(rows,indent=2)+'\n')
lines=['# Workplace recovery retests','','The three skill-agent retests use Sol medium, an 18-call budget and fresh official task containers. '
       'The frozen recovery source and source manifest are stored under `results/workplace_recovery_v1/`; NPCs use GPT-4.1-mini. '
       'The source includes the SDK migration, so it differs in more than recovery from the pre-SDK baseline. '
       'NPC responses differ across runs. Runtime status and official score measure different things.','',
       '| Task | Official score | Runtime status | Calls | Input | Output | Reasoning | Elapsed s | Errors | Estimated agent cost |',
       '|---|---:|---|---:|---:|---:|---:|---:|---:|---:|']
for r in rows:
    score=r['score'];cost=(2*r['input']+10*r['output'])/1_000_000
    lines.append(f"| {r['task']} | {score['result']}/{score['total']} | {r['status']} | {r['calls']} | {r['input']:,} | {r['output']:,} | {r['reasoning']:,} | {r['latency']} | {r['errors']} | ${cost:.4f} |")
v2path=Path('results/workplace_recovery_attendance_v2/attendance/skill')
v2=None
if (v2path/'evaluation.json').exists():
    v2=namespace['summarize']('skill',v2path);score=v2['score'];cost=(2*v2['input']+10*v2['output'])/1_000_000
    lines.append(f"| attendance (later fix) | {score['result']}/{score['total']} | {v2['status']} | {v2['calls']} | {v2['input']:,} | {v2['output']:,} | {v2['reasoning']:,} | {v2['latency']} | {v2['errors']} | ${cost:.4f} |")
lines += ['', 'Estimated agent cost assumes $2/M input and $10/M output; simulator, evaluator and setup are excluded. '
          'Each run used host provisioning and RocketChat authentication; no host supplied a task-specific plan. '
          'See `metrics.json` and sanitized traces in the ignored results directory for calls by purpose, executed skills, '
          'action and poll counts, errors and recovery outcomes. Operational snapshots are access-restricted but unencrypted.', '',
          'For the interviewer retest, a file copied independently from the stopped task container matched the respondent '
          'whose reply was interpreted as affirmative. This does not establish that all evaluator checkpoints or other task '
          'requirements were met. Budget and attendance outputs have not been independently verified.', '',
          'Later local safety changes block repeat attempts for uncertain communication, allow reuse of resolved partial '
          'bindings in a revised plan, reject previously used or archived output names, handle incomplete plans without a planner, redact action-failure timeline entries, '
          'and skip blocked roots in the general event manager. They are covered by local tests '
          'but are not present in this frozen live build. See [the diagnosis](WORKPLACE_RECOVERY_ANALYSIS.md) for limitations.']
if any(r['task']=='budget' for r in rows):
    lines += ['', 'In the budget retest, the 401 triggered replanning with the collected requests preserved. '
              'The planner inspected alternatives and asked for a catalog link; two clarification attempts later exhausted '
              'their limit, semantic interpretation also failed, and the 18-call budget was exhausted. '
              'The root ended blocked, rather than silently remaining active.']
if any(r['task']=='attendance' for r in rows):
    lines += ['', 'The attendance run recovered from clarification exhaustion, but a later plan reused an archived output name. '
              'Creating that binding raised a duplicate-binding exception and the driver stopped with the root still active. '
              'The subsequent pre-install validation fix is tested locally and was not part of this run.']
if v2:
    lines += ['', 'The later attendance run used its own frozen source under `results/workplace_recovery_attendance_v2/`. '
              'It exhausted its budget after a type mismatch, rejected attempts to repeat uncertain communication, '
              'and a semantic interpretation requiring clarification; it ended blocked without a driver exception. '
              'The duplicate-output scenario was not observed in this run, so this is not a live proof of that fix.']
missing=[x for x in ('interviewer','budget','attendance') if not any(r['task']==x for r in rows)]
if missing:lines+=['','No official result available yet: '+', '.join(missing)+'.']
Path('WORKPLACE_RECOVERY_EVALUATION.md').write_text('\n'.join(lines)+'\n')
print(json.dumps(rows,indent=2))
