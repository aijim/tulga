"""Summarize every selected held-out run; never read task evaluator definitions."""
import ast,json,subprocess
from pathlib import Path

root=Path('results/workplace_heldout_v1');selection=json.loads((root/'selection.json').read_text())
source=Path('experiments/report_workplace_autonomous.py');tree=ast.parse(source.read_text());tree.body=[n for n in tree.body if isinstance(n,(ast.Import,ast.ImportFrom,ast.FunctionDef))];scope={};exec(compile(tree,str(source),'exec'),scope)
rows=[]
for index,task in enumerate(selection['heldout_tasks'],1):
 for mode in ('history','skill'):
  path=root/task/mode;record={'task':task,'mode':mode,'status':'not_run','score':None,'independent_correctness':'not_assessed'}
  image=subprocess.run(['docker','inspect','--format','{{.Image}}',f'ochs4-heldout-{index}-{mode}'],capture_output=True,text=True)
  record['container_image_id']=image.stdout.strip() if image.returncode==0 else None
  if (path/'trace.json').exists() or (path/'start.json').exists():
   record.update(scope['summarize'](mode,path))
   if mode=='skill':
    state=json.loads((path/('resume.json' if (path/'resume.json').exists() else 'start.json')).read_text()).get('runtime_snapshot',{});skills=state.get('agent_state',{}).get('__skills__',{});work=state.get('agent_state',{}).get('__workplace_events__',{});record['max_active_plan_steps']=skills.get('plan_metrics',{}).get('autonomous',{}).get('max_active_steps');record['plan_fragments']=skills.get('plan_metrics',{}).get('autonomous',{}).get('fragments');record['total_completed_frames']=sum(v.get('status')=='completed' for k,v in state.get('frames',{}).items() if k!='autonomous');record['recovery_outcomes']=len(skills.get('outcomes',{}).get('autonomous',[]));record['external_action_starts']=sum(x.get('event')=='action_started' for x in work.get('timeline',[]))
    steps=skills.get('archived_steps',{}).get('autonomous',[])+skills.get('plans',{}).get('autonomous',{}).get('steps',[]);record['skills']=[step['skill'] for step in steps if 'autonomous:'+step['id'] in state.get('frames',{})]
  elif path.exists():record['status']='setup_failed' if (path/'init.exit').exists() and (path/'init.exit').read_text().strip()!='0' else 'in_progress_or_setup_failed'
  if mode=='history' and (path/'trace.json').exists():
   trace=json.loads((path/'trace.json').read_text());record['error_messages']=[str(x) for x in trace.get('errors',[])]
  elif mode=='skill' and ((path/'resume.json').exists() or (path/'start.json').exists()):
   raw=json.loads((path/('resume.json' if (path/'resume.json').exists() else 'start.json')).read_text());state=raw.get('runtime_snapshot',{}).get('agent_state',{}).get('__skills__',{});record['error_messages']=[str(x.get('error','')) for x in state.get('errors',[])];record['driver_error']=raw.get('error')
  if task=='ds-fix-table-values-and-missing-answers' or (task=='finance-create-10k-income-report' and mode=='skill'):record['independent_correctness']='partially_checked; see report'
  rows.append(record)
root.joinpath('metrics.json').write_text(json.dumps(rows,indent=2)+'\n')
lines=['# Held-out workplace comparison','','Selection and frozen source are recorded in `results/workplace_heldout_v1/selection.json` and `source_commit.txt`. Each cell is one official-task run; missing results are retained. Model and NPC costs are separated: usage below counts agent calls only. Independent correctness checks are limited as described below.','', '| Task | Condition | Official | Runtime | Calls | Input | Output | Reasoning | Time s | External action starts | Completed frames | Recovery outcomes | Max active plan |','|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
for r in rows:
 score=r.get('score');score=f"{score['result']}/{score['total']}" if score else 'unavailable'
 lines.append(f"| {r['task']} | {r['mode']} | {score} | {r.get('status')} | {r.get('calls','—')} | {r.get('input','—')} | {r.get('output','—')} | {r.get('reasoning','—')} | {r.get('latency','—')} | {r.get('external_action_starts',r.get('actions','—'))} | {r.get('total_completed_frames','—')} | {r.get('recovery_outcomes','—')} | {r.get('max_active_plan_steps','—')} |")
lines+=['','Selection was stratified on public task-name prefixes, not on verified execution patterns. Missing or unsupported capabilities, setup failures and timeouts must not be silently dropped. The history condition executes requests sequentially; the skill condition has reusable skill contracts and asynchronous waits. Both use the same registered workplace service capabilities, but interfaces and host setup are not identical. History uses a single 330-second soft deadline; skills use 90 seconds in the first process and 240 after restart. Neither is a hard deadline. History action counts are high-level selections, whereas skill counts include nested service actions; they are not directly comparable. Completed frames include skill and collection-child frames and do not count every internal operation. Host initialization and authentication are required for each condition.']
lines+=['','| Condition | Official full successes / scored | Runtime completed / observed | Input tokens | Output tokens | Calls |','|---|---:|---:|---:|---:|---:|']
for mode in ('history','skill'):
 subset=[r for r in rows if r['mode']==mode];scored=[r for r in subset if r.get('score')];observed=[r for r in subset if r.get('calls') is not None];success=sum(r['score']['result']==r['score']['total'] for r in scored);complete=sum(r.get('status')=='completed' for r in observed)
 lines.append(f"| {mode} | {success}/{len(scored)} | {complete}/{len(observed)} | {sum(r.get('input',0) for r in observed):,} | {sum(r.get('output',0) for r in observed):,} | {sum(r.get('calls',0) for r in observed)} |")
lines+=['','Unreported provider usage and missing official scores are not assumed to be zero; totals are sums of recorded usage, and must not be treated as complete if records are missing.']
lines+=['','| Condition | Mean input per recorded call | Mean input per runtime-completed task |','|---|---:|---:|']
for mode in ('history','skill'):
 subset=[r for r in rows if r['mode']==mode and r.get('calls') is not None];done=[r for r in subset if r.get('status')=='completed'];calls=sum(r.get('calls',0) for r in subset);tokens=sum(r.get('input',0) for r in subset)
 per_call=f'{tokens/calls:,.1f}' if calls else 'unavailable';per_done=f'{sum(r.get("input",0) for r in done)/len(done):,.1f}' if done else 'unavailable'
 lines.append(f'| {mode} | {per_call} | {per_done} |')
lines+=['','Runtime completion does not establish official success or substantive correctness. Incomplete tasks are excluded only from the second column, and must not be interpreted as successful work.']
paired=[]
for task in selection['heldout_tasks']:
 history=next(r for r in rows if r['task']==task and r['mode']=='history');skill=next(r for r in rows if r['task']==task and r['mode']=='skill')
 if history.get('status')=='completed' and skill.get('status')=='completed':paired.append((history,skill))
if paired:
 lines+=['',f"For the {len(paired)} tasks where both runtimes reported completion, recorded input totals were {sum(a.get('input',0) for a,b in paired):,} for history and {sum(b.get('input',0) for a,b in paired):,} for skills. Only {sum(bool(a.get('score') and b.get('score') and a['score']['result']==a['score']['total'] and b['score']['result']==b['score']['total']) for a,b in paired)} of these pairs had full official success in both conditions. Runtime completion still does not establish semantic correctness."]
def classify(record):
 text=' '.join(record.get('error_messages',[])+[str(record.get('driver_error') or '')]).lower();found=[]
 for category,patterns in [('authorization',('401','403','authorization_required','permissionerror')),('timeout',('timeout','timed out','deadline')),('budget',('budget exhausted','budget exceeded')),('semantic_clarification',('semantic interpretation requires clarification','clarification limit')),('unsupported_capability',('unknown action','unknown tool','unsupported','not registered')),('invalid_decision_or_schema',('validationerror','invalid decision','input contract','jsondecodeerror','duplicate binding')),('external_execution',('container file action failed','service request failed','browser error'))]:
  if any(p in text for p in patterns):found.append(category)
 return found or (['unclassified_error'] if text.strip() else [])
lines+=['','| Condition | Recorded failure signals |','|---|---|']
for mode in ('history','skill'):
 counts={}
 for record in rows:
  if record['mode']==mode:
   for category in classify(record):counts[category]=counts.get(category,0)+1
 lines.append('| '+mode+' | '+(', '.join(f'{name}: {count}' for name,count in sorted(counts.items())) or 'none recorded')+' |')
lines+=['','These are coarse, nonexclusive keyword signals from recorded errors, not adjudicated root causes; official failures without recorded errors need separate review.']
lines+=['','## Limited independent checks','',
        'For the official 6/6 spreadsheet-cleaning task, both generated workbooks replaced all 24 source `x` markers with zero. Both wrote a sheet named `Sheet` whereas the input sheet was named `data`, and both replaced other source formulas with values. Answer correctness, formatting and whether those changes violate the intended deliverable were not fully assessed. The official scores remain 6/6.','',
        'For the official 6/6 skill-run income report, a separately opened CSV had the six requested column names and eight rows; all sixteen reported percentage changes matched independent decimal arithmetic from the values in that CSV. The underlying values were not independently reconciled to all eight 10-K source documents, and the final recommendation was not independently adjudicated.','',
        'The skill survey run received 3/3 officially but its root remained active when the deadline was reached, with no pending waits and recorded timeout and clarification errors. Official success does not establish semantic correctness or completed runtime execution. Other held-out task outcomes have not received independent substantive correctness review.','',
        'Two Plane-dependent tasks failed initialization for both architectures: the health endpoint returned HTTP 400 until the 180-second setup timeout. They have no official results and are not treated as scored failures. Several scored tasks reported missing files, tool errors or semantic clarification; error signals above are not a substitute for a complete per-task root-cause review. The 10-K input-token totals are unusually large and materially affect aggregate token sums.']
Path('WORKPLACE_HELDOUT_EVALUATION.md').write_text('\n'.join(lines)+'\n');print('records',len(rows),'official results',sum(x.get('score') is not None for x in rows))
