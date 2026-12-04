"""Summarize every selected held-out run; never read task evaluator definitions."""
import ast,json
from pathlib import Path

root=Path('results/workplace_heldout_v1');selection=json.loads((root/'selection.json').read_text())
source=Path('experiments/report_workplace_autonomous.py');tree=ast.parse(source.read_text());tree.body=[n for n in tree.body if isinstance(n,(ast.Import,ast.ImportFrom,ast.FunctionDef))];scope={};exec(compile(tree,str(source),'exec'),scope)
rows=[]
for task in selection['heldout_tasks']:
 for mode in ('history','skill'):
  path=root/task/mode;record={'task':task,'mode':mode,'status':'not_run','score':None,'independent_correctness':'not_assessed'}
  if (path/'trace.json').exists() or (path/'start.json').exists():
   record.update(scope['summarize'](mode,path))
   if mode=='skill':
    state=json.loads((path/('resume.json' if (path/'resume.json').exists() else 'start.json')).read_text()).get('runtime_snapshot',{});skills=state.get('agent_state',{}).get('__skills__',{});work=state.get('agent_state',{}).get('__workplace_events__',{});record['max_active_plan_steps']=skills.get('plan_metrics',{}).get('autonomous',{}).get('max_active_steps');record['plan_fragments']=skills.get('plan_metrics',{}).get('autonomous',{}).get('fragments');record['total_completed_frames']=sum(v.get('status')=='completed' for k,v in state.get('frames',{}).items() if k!='autonomous');record['recovery_outcomes']=len(skills.get('outcomes',{}).get('autonomous',[]));record['external_action_starts']=sum(x.get('event')=='action_started' for x in work.get('timeline',[]))
  elif path.exists():record['status']='setup_failed_or_incomplete'
  rows.append(record)
root.joinpath('metrics.json').write_text(json.dumps(rows,indent=2)+'\n')
lines=['# Held-out workplace comparison','','Selection and frozen source are recorded in `results/workplace_heldout_v1/selection.json` and `source_commit.txt`. Each cell is one official-task run; missing results are retained. Model and NPC costs are separated: usage below counts agent calls only. Independent correctness has not been assessed.','', '| Task | Condition | Official | Runtime | Calls | Input | Output | Reasoning | Time s | External action starts | Max active plan |','|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|']
for r in rows:
 score=r.get('score');score=f"{score['result']}/{score['total']}" if score else 'unavailable'
 lines.append(f"| {r['task']} | {r['mode']} | {score} | {r.get('status')} | {r.get('calls','—')} | {r.get('input','—')} | {r.get('output','—')} | {r.get('reasoning','—')} | {r.get('latency','—')} | {r.get('external_action_starts',r.get('actions','—'))} | {r.get('max_active_plan_steps','—')} |")
lines+=['','Selection was stratified on public task-name prefixes, not on verified execution patterns. Missing or unsupported capabilities, setup failures and timeouts must not be silently dropped. The history condition executes requests sequentially; the skill condition has reusable skill contracts and asynchronous waits. Both use the same registered workplace service capabilities, but interfaces and host setup are not identical. History uses a single 330-second soft deadline; skills use 90 seconds in the first process and 240 after restart. Neither is a hard deadline. Detailed failure analysis and independent correctness require review of traces after the complete batch, outside the agent.']
Path('WORKPLACE_HELDOUT_EVALUATION.md').write_text('\n'.join(lines)+'\n');print('records',len(rows),'official results',sum(x.get('score') is not None for x in rows))
