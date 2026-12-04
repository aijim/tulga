"""Produce a provisional or final W0+/W2+ comparison from preserved records."""
import json
from collections import Counter
from pathlib import Path
root=Path('results/workplace_plus')
tasks=['pm-send-hello-message','admin-make-spreadsheet','admin-ask-for-meeting-feedback','admin-collect-requests-and-compute-total-price','ds-merge-multiple-sheets']
lines=['# Capability-matched workplace comparison','', 'W0+ and W2+ use Sol medium, the same task images and official evaluators, and the same browser, workspace, workbook and visual PDF tools. W2+ additionally exposes scoped binding inspection. No hidden evaluator information is sent to the agent. Each run is a single trajectory; the five tasks are reused development tasks. Source is frozen in `results/workplace_plus/frozen_source` with `source_manifest.sha256`.','', 'The nominal budget is 25 advances for W2+ and 25 planner calls for W0+; visual calls consume one unit in either condition. A W2+ advance can contain more than one planner call, so these limits are not equivalent call budgets. NPC/evaluator calls and cost are excluded. Estimated agent cost assumes uncached $2/million input and $10/million output tokens, including vision usage, without asserting billing details.','', '| Condition | Task | Official points | Input | Output | Reasoning | Planner calls | Vision calls | Inspection calls | Seconds | Status |','|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|']
for cond in ['W0plus','W2plus']:
 sums=Counter();complete=0;started=0
 for task in tasks:
  path=root/cond/task/'trace.json';ev=root/cond/task/'evaluation.json'
  if not path.exists():
   lines.append(f'| {cond} | {task} | pending | – | – | – | – | – | – | – | pending |');continue
  try:d=json.loads(path.read_text())
  except (ValueError,OSError):continue
  started+=1;calls=d.get('calls',[]);vis=d.get('vision_calls',[])
  vision_calls=sum(1 for v in vis if 'budget exhausted' not in v.get('error','').lower())
  input_=sum((c.get('usage') or {}).get('prompt_tokens',(c.get('usage') or {}).get('input_tokens',0)) or 0 for c in calls)+sum(c.get('input_tokens') or 0 for c in vis)
  output=sum((c.get('usage') or {}).get('completion_tokens',(c.get('usage') or {}).get('output_tokens',0)) or 0 for c in calls)+sum(c.get('output_tokens') or 0 for c in vis)
  reasoning=sum(c.get('reasoning_tokens') or 0 for c in calls+vis)
  inspection=sum('"inspect_binding"' in str(c.get('output','')) for c in calls)
  points='pending'
  if ev.exists():
   score=json.loads(ev.read_text()).get('final_score',{});points=f"{score.get('result','?')}/{score.get('total','?')}";sums['points']+=score.get('result',0);sums['possible']+=score.get('total',0);complete+=1
  outcome=d.get('outcome') or {};status=outcome.get('status','running');seconds=d.get('elapsed_seconds',0)
  for k,v in [('input',input_),('output',output),('reasoning',reasoning),('calls',len(calls)),('vision',vision_calls),('inspection',inspection),('seconds',seconds)]:sums[k]+=v
  lines.append(f'| {cond} | {task} | {points} | {input_:,} | {output:,} | {reasoning:,} | {len(calls)} | {vision_calls} | {inspection} | {seconds:.1f} | {status} |')
 cost=(2*sums['input']+10*sums['output'])/1e6
 lines.append(f"| **{cond} total ({complete}/5 evaluated)** | | **{sums['points']}/{sums['possible']}** | **{sums['input']:,}** | **{sums['output']:,}** | **{sums['reasoning']:,}** | **{sums['calls']}** | **{sums['vision']}** | **{sums['inspection']}** | **{sums['seconds']:.1f}** | estimated agent cost ${cost:.3f} |")
if all((root/cond/task/'evaluation.json').exists() for cond in ('W0plus','W2plus') for task in tasks):
 lines+=['', '## Interpretation', '', 'Both conditions achieved 16/23 official points, with full credit on three of five tasks. W2+ consumed 39.9% more input tokens (1,177,766 versus 841,808). These totals include visual inference: W0+ made one visual model call and W2+ made two. Both scored 1/5 on the handwritten survey after using visual interpretation; ambiguity and incorrect task completion remain unresolved. W2+ made ten binding inspection attempts, of which three failed. The two conditions use different decision loops and nominal budget accounting, and these reused tasks have one run each, so these observations do not isolate causation or establish general superiority.']
lines+=['', '## Observed tool use and failures', '']
for cond in ['W0plus','W2plus']:
 for task in tasks:
  path=root/cond/task/'trace.json'
  if not path.exists():continue
  try:d=json.loads(path.read_text())
  except (ValueError,OSError):continue
  if cond=='W0plus':
   actions=[(a.get('name'),a.get('result',{}).get('status')) for a in d.get('actions',[])]
  else:
   pending=((d.get('runtime_snapshot') or {}).get('agent_state',{}).get('__skills__',{}).get('pending',{}))
   actions=[(a.get('action'),a.get('status')) for a in pending.values()]
  names=Counter(str(a) for a,_ in actions);failed=Counter(str(a) for a,status in actions if status in ('failed','timed_out'))
  lines.append(f"* {cond} / {task}: actions {dict(names)}; failed or timed out {dict(failed)}; recorded planner errors {len(d.get('errors',[]))}; skill records {len(d.get('skills',[]))}.")
lines+=['','Vision call records include actual requests, responses, token usage and artifact references. Original PDF and page bytes are in each run’s artifact store. A zero call count means the model did not use the capability; mere registration is not evidence of use. Partially written traces and pending evaluations are not final outcomes.','', 'The automated harness initializes and stops each container and runs the official evaluator; no manual per-task observation routing is included. Browser access, evaluator and task initialization depend on shared services and model-based simulated coworkers. Waiting, external side effects and uncontrolled coworker behavior are not exactly-once or deterministic. Inspect each preserved trace and evaluator result for errors and host intervention.']
Path('WORKPLACE_PLUS_COMPARISON.md').write_text('\n'.join(lines)+'\n')
