"""Report frozen state-context regression and held-out task results."""
import json
from pathlib import Path
from collections import Counter
base=Path('results/workplace_state_eval');tasks=['pm-send-hello-message','admin-make-spreadsheet','admin-ask-for-meeting-feedback','admin-collect-requests-and-compute-total-price','ds-merge-multiple-sheets'];held=['ds-find-meeting-spreadsheet','pm-create-channel-message']
lines=['# State-context workplace evaluation','', 'One run per task with Sol medium and official evaluators. State-context retains user interactions and action history while omitting only redundant completed lifecycle events. The conventional baseline is frozen W0+; the previous artifact-backed condition is frozen W2+. The W0+ budget counts model calls and the state-context budget counts runtime advances, so they are not strictly equivalent. Input and output usage includes image-model calls. Costs, when estimated, assume uncached $2/$10 per million and exclude evaluator and NPC calls.','', '| Dataset | Condition | Task | Official | Input | Output | Reasoning | Planner calls | Vision calls | Seconds | Outcome |','|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|']
groups=[('regression','W0plus',Path('results/workplace_plus/W0plus'),tasks),('regression','W2plus',Path('results/workplace_plus/W2plus'),tasks),('regression','state_context',base/'state_context',tasks),('unused','W0plus',base/'heldout/W0plus',held),('unused','state_context',base/'heldout/state_context',held)]
for dataset,condition,root,items in groups:
 sums=Counter();completed=0
 for task in items:
  path=root/task/'trace.json';ev=root/task/'evaluation.json'
  if not path.exists():lines.append(f'| {dataset} | {condition} | {task} | pending or setup failed | – | – | – | – | – | – | – |');continue
  try:d=json.loads(path.read_text())
  except (OSError,ValueError):continue
  cs=d.get('calls',[]);vs=d.get('vision_calls',[]);inp=sum(((c.get('usage') or {}).get('prompt_tokens') or (c.get('usage') or {}).get('input_tokens') or 0) for c in cs)+sum(c.get('input_tokens') or 0 for c in vs);out=sum(((c.get('usage') or {}).get('completion_tokens') or (c.get('usage') or {}).get('output_tokens') or 0) for c in cs)+sum(c.get('output_tokens') or 0 for c in vs);reasoning=sum(c.get('reasoning_tokens') or 0 for c in cs+vs);vis=sum('budget exhausted' not in c.get('error','').lower() for c in vs);score='pending'
  if ev.exists():
   x=json.loads(ev.read_text())['final_score'];score=f"{x['result']}/{x['total']}";sums['points']+=x['result'];sums['possible']+=x['total'];sums['full']+=int(x['result']==x['total']);completed+=1
  for k,v in [('input',inp),('output',out),('reasoning',reasoning),('calls',len(cs)),('vision',vis),('seconds',d.get('elapsed_seconds',0))]:sums[k]+=v
  lines.append(f"| {dataset} | {condition} | {task} | {score} | {inp:,} | {out:,} | {reasoning:,} | {len(cs)} | {vis} | {d.get('elapsed_seconds',0):.1f} | {(d.get('outcome') or {}).get('status','running')} |")
 lines.append(f"| {dataset} | **{condition} total ({completed}/{len(items)})** | | **{sums['points']}/{sums['possible']}**, {sums['full']} full | **{sums['input']:,}** | **{sums['output']:,}** | **{sums['reasoning']:,}** | **{sums['calls']}** | **{sums['vision']}** | **{sums['seconds']:.1f}** | agent cost ${(2*sums['input']+10*sums['output'])/1e6:.3f} |")
lines+=['', '## Runtime inspection and context use', '']
for dataset,condition,root,items in groups:
 if condition!='state_context':continue
 for task in items:
  path=root/task/'trace.json'
  if not path.exists():continue
  try:d=json.loads(path.read_text())
  except (ValueError,OSError):continue
  pending=(d.get('runtime_snapshot') or {}).get('agent_state',{}).get('__skills__',{}).get('pending',{})
  inspections=[x for x in pending.values() if x.get('action')=='inspect_binding'];fails=sum(x.get('status')=='failed' for x in inspections)
  purposes=Counter(c.get('kind','unknown') for c in d.get('calls',[]));contexts=[c.get('prompt',{}).get('active_context',{}) for c in d.get('calls',[])];events=sum(len(c.get('active_history',[])) for c in contexts)
  lines.append(f"* {dataset} / {task}: {len(inspections)} inspections, {fails} failed; planner purposes {dict(purposes)}; {events} retained lifecycle-event occurrences; {len(d.get('errors',[]))} recorded planner errors.")
lines+=['','Complete prompts, observations, snapshots, usage and errors are stored under `results/workplace_state_eval`. Pending or setup-failed cases are not official failures. See `WORKPLACE_STATE_AUDIT.md` for offline estimates, inspection replays, timeout limitations and the survey evidence. The held-out task selection was recorded before execution in `results/workplace_state_eval/heldout_selection.md`.']
Path('WORKPLACE_STATE_EVALUATION.md').write_text('\n'.join(lines)+'\n')
