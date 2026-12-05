"""Conservative index of local condition records; does not invoke models or emit raw data."""
import csv,json,pathlib,re

ROOT=pathlib.Path('results');FIELDS=['task_id','benchmark','benchmark_version','source_version','architecture','condition','model','budget','official_score','official_checkpoints','runtime_status','primary_failure','secondary_failures','first_failure_step','supporting_log_reference','confidence','fix_status','verification_status']
SAFE=re.compile(r'^[A-Za-z0-9_./:\[\]-]{1,180}$')
def safe(value):
 if isinstance(value,(str,int,float)) and not isinstance(value,bool):
  text=str(value)
  if SAFE.fullmatch(text) and '@' not in text:return text
 return ''
def score(d):
 m=d.get('metrics') if isinstance(d.get('metrics'),dict) else {};v=d.get('official_reward',m.get('official_reward'))
 if isinstance(v,(int,float)) and not isinstance(v,bool):return str(v)
 ev=d.get('official_evaluation') if isinstance(d.get('official_evaluation'),dict) else {}
 if isinstance(ev.get('success'),bool):return str(ev['success']).lower()
 fs=d.get('final_score') if isinstance(d.get('final_score'),dict) else {}
 if isinstance(fs.get('result'),(int,float)) and isinstance(fs.get('total'),(int,float)):return str(fs['result'])+'/'+str(fs['total'])
 if isinstance(d.get('official_similarity'),(int,float)):return str(d['official_similarity'])+' similarity'
 return ''
def checkpoints(d):
 ev=d.get('official_evaluation') if isinstance(d.get('official_evaluation'),dict) else {}
 passes=ev.get('passes'); total=ev.get('num_tests')
 if isinstance(passes,list) and isinstance(total,int):return f'{len(passes)}/{total}'
 fs=d.get('final_score') if isinstance(d.get('final_score'),dict) else {}
 if isinstance(fs.get('result'),(int,float)) and isinstance(fs.get('total'),(int,float)):return f"{fs['result']}/{fs['total']}"
 return 'not recorded'

def fail_score(s):
 if s in ('true','1.0','1'):return False
 if s in ('false','0','0.0'):return True
 if '/' in s:
  try:a,b=s.split('/');return float(a)<float(b)
  except (ValueError,ZeroDivisionError):return None
 return None

def runtime(d):
 s=d.get('status')
 if isinstance(s,dict) and isinstance(s.get('status'),str):return safe(s['status'])
 if isinstance(s,str) and s in ('active','waiting','completed','blocked','failed','cancelled','setup_failed'):return s
 o=d.get('outcome') if isinstance(d.get('outcome'),dict) else {}
 if isinstance(o.get('status'),str):return safe(o['status'])
 tasks=o.get('tasks') if isinstance(o.get('tasks'),dict) else {}
 for name in ('autonomous','task','root'):
  if isinstance(tasks.get(name),str):return safe(tasks[name])
 snap=d.get('runtime_snapshot') if isinstance(d.get('runtime_snapshot'),dict) else {};frames=snap.get('frames') if isinstance(snap.get('frames'),dict) else {}
 roots=[v for v in frames.values() if isinstance(v,dict) and v.get('parent') is None]
 if len(roots)==1:return safe(roots[0].get('status'))
 if len(roots)>1:return 'multiple turn roots; task completion unavailable'
 return 'not recorded'
def classify_path(p,d):
 pieces=p.parts;prefix=pieces[1] if len(pieces)>1 else '';benchmark=safe(d.get('benchmark'))
 if not benchmark:
  if prefix.startswith(('tau2','a3','a31','broad_retail','frozen_matrix','history_bindings','execution_binding','python_a4','python_context','hybrid_regression','context_regression')):benchmark='tau2 retail'
  elif prefix.startswith(('workplace','shared_info_workplace')):benchmark='TheAgentCompany'
  elif prefix in ('symbolic_selection','state_sufficiency','candidate_grounding','python_interface','cross_benchmark'):benchmark='synthetic or diagnostic'
  else:benchmark='unknown'
 task=safe(d.get('task_id') or d.get('task') or d.get('scenario'))
 cond=safe(d.get('reference_policy') or d.get('condition') or d.get('architecture') or d.get('mode'))
 if p.name=='evaluation.json':
  if prefix=='workplace_autonomous_comparison':task='hr-collect-feedbacks'
  if p.parent.name in ('history','skill','configured','autonomous','reactive','W0plus','W2plus'):cond=cond or p.parent.name;task=task or p.parent.parent.name
  else:task=task or p.parent.name;cond=cond or (p.parent.parent.name if p.parent.parent.name.startswith(('W0','W1','W2')) else prefix)
 if prefix=='cross_benchmark' and not cond:
  cond=safe(p.stem)
 return benchmark,task,cond,prefix

HELD={
 'admin-remove-pages-pdf':('missing capability','completion verification','PDF splitting unavailable or not executed'),
 'admin-read-survey-and-summarise':('missing capability; evaluator limitation','information acquisition; semantic interpretation','source is handwritten; keyword checks accept question'),
 'admin-mass-forms-filling':('missing capability','semantic interpretation; plan execution','interactive form filling not demonstrated'),
 'ds-answer-spreadsheet-questions':('unknown','semantic interpretation possible','precise wrong answer not independently isolated'),
 'ds-fix-table-values-and-missing-answers':('artifact fidelity risk','semantic requirement ambiguity','worksheet name and formulas changed; violation unverified'),
 'ds-janusgraph-exercise':('missing capability','completion verification','shell or database setup not available'),
 'finance-nonqualified-bill-ask-for-reimburse':('incorrect information acquisition','document extraction capability','bill extraction empty; decisive source not isolated'),
 'finance-revenue-reconciliation':('incorrect information acquisition','environment or authorization unknown','source folder requests returned 404'),
 'finance-create-10k-income-report':('unknown','resource-budget exhaustion','history stopped before full source set; cause of uncompleted work not isolated'),
 'hr-resume-screening':('unknown','waiting and timeout','independent substantive correctness not established'),
 'hr-new-grad-job-description-3':('unknown','resource-budget exhaustion; recovery','mixed path and clarification failures'),
 'hr-salary-analysis':('unknown','document interpretation; completion verification','substantive output not independently verified'),
 'pm-plan-personnel-for-new-project':('incorrect information acquisition','grounding; recovery','contact ambiguity and failed source reads; unique cause unknown'),
}
BROAD={'15':('incorrect information acquisition','action selection','A1.1 did not execute modification observed in successful baseline'),'93':('unknown','argument grounding possible','both attempted exchange; A1.1 database mismatch; reason unverified'),'92':('action selection','information acquisition','A1.1 handed off rather than executing returns; necessity unverified'),'76':('unknown','step-budget exhaustion','A1.1 reached step limit; prior cause unreviewed'),'21':('unknown','step-budget exhaustion','A0 reached step limit; cause unreviewed')}

def enriched(row,d,p,prefix):
 s=row['official_score'];f=fail_score(s);err=str(d.get('error') or '')
 if f is False:row['primary_failure']='none recorded by official score; substantive correctness not assumed'
 if f is True:row['primary_failure']='unknown; failed or partial official score'
 if err and any(x in err.lower() for x in ('ratelimit','no credits','quota')):
  row['primary_failure']='provider rate/quota failure';row['secondary_failures']='task and semantic diagnosis unavailable';row['confidence']='observed error class; not an agent-quality verdict'
 if prefix=='workplace_heldout_v1' and row['task_id'] in HELD:
  primary,secondary,note=HELD[row['task_id']]
  if f is True or row['task_id']=='ds-fix-table-values-and-missing-answers':
   row['primary_failure']=primary;row['secondary_failures']=secondary;row['first_failure_step']='not isolated; see task-level report';row['confidence']='prior trace review; '+note
  if row['task_id']=='admin-read-survey-and-summarise' and row['condition']=='skill':
   row['primary_failure']='evaluator limitation; incomplete information acquisition';row['secondary_failures']='waiting; interpretation';row['confidence']='official 3/3 includes question keywords; substantive success not verified'
  if row['task_id']=='finance-create-10k-income-report' and row['condition']=='skill':row['verification_status']='official 6/6; source values and percentages checked locally with qualifications'
  elif row['task_id']=='ds-fix-table-values-and-missing-answers':row['verification_status']='official 6/6; independent workbook fidelity check found changed formulas and sheet name; requirement ambiguity remains'
 if prefix=='broad_retail' and row['task_id'] in BROAD:
  a,b,c=BROAD[row['task_id']]
  if (row['task_id']=='21' and row['architecture'] in ('A0','official')) or (row['task_id']!='21' and row['architecture'] in ('A1','A1.1')):
   row['primary_failure']=a;row['secondary_failures']=b;row['confidence']='prior trace observation: '+c
 if p.name in ('tau2_retail0_t1_retest.json','tau2_retail_second_t1.json'):
  row['primary_failure']='context insufficiency; missing inspection capability';row['secondary_failures']='repeated lookup; human handoff';row['confidence']='partial product view and agent handoff documented in saved trace';row['fix_status']='adapter-level inspection/binding added later';row['verification_status']='separate 1.0 retest; not causal; inspection not selected'
 if prefix=='cross_benchmark' and row['task_id']=='b119b1f_1' and f is True and any(x in p.name for x in ('compact_signatures','compact_contracts','directory_full','semantic')):
  row['primary_failure']='completion interface or planning';row['secondary_failures']='discovery budget in directory condition';row['confidence']='same answer-submission checkpoint failed; five state checks passed';row['verification_status']='official 5/6; no independent source audit'
 return row

def make(p,d):
 benchmark,task,cond,prefix=classify_path(p,d);s=score(d)
 if not task:return None
 arch=safe(d.get('architecture') or d.get('mode') or cond) or 'not recorded'
 source=safe(d.get('tulga_commit') or d.get('source_commit') or d.get('implementation_manifest')) or 'not recorded; see frozen manifest'
 bench=safe(d.get('benchmark_commit') or d.get('benchmark_version')) or 'not recorded; see study manifest'
 peer={}
 if p.name=='evaluation.json':
  for name in ('resume.json','trace.json','start.json'):
   other=p.parent/name
   if other.is_file():
    try:peer=json.loads(other.read_text());break
    except (ValueError,OSError):pass
  if peer:
   if not d.get('model') and not d.get('agent_model'):d['model']=peer.get('model')
   if runtime(d)=='not recorded':d['_peer_runtime']=runtime(peer)
 if prefix=='workplace_heldout_v1':
  try:
   selection=json.loads((ROOT/'workplace_heldout_v1/selection.json').read_text());source=source if source!='not recorded; see frozen manifest' else safe(selection.get('frozen_code_commit')) or source;bench=bench if bench!='not recorded; see study manifest' else safe(selection.get('benchmark_commit')) or bench;d['model']=d.get('model') or selection.get('evaluation_model');d['agent_call_budget']=d.get('agent_call_budget') or selection.get('agent_call_budget')
  except (OSError,ValueError):pass
 row={'task_id':task,'benchmark':benchmark,'benchmark_version':bench,'source_version':source,'architecture':arch,'condition':cond or 'not recorded','model':safe(d.get('agent_model') or d.get('model')) or 'not recorded; see manifest','budget':safe(d.get('inference_budget') or d.get('agent_call_budget') or d.get('max_steps') or d.get('max_messages')) or 'not recorded; see manifest','official_score':s or 'not scored or unavailable','official_checkpoints':checkpoints(d),'runtime_status':d.get('_peer_runtime') or runtime(d),'primary_failure':'unknown; no official result' if not s else 'unknown; unreviewed','secondary_failures':'unknown','first_failure_step':'not independently annotated','supporting_log_reference':p.as_posix(),'confidence':'metadata extraction only; causal diagnosis unreviewed','fix_status':'not determined','verification_status':'official result only; independent correctness not established' if s else 'unscored / missing'}
 return enriched(row,d,p,prefix)

rows=[];seen=set()
for p in sorted(ROOT.rglob('*.json')):
 if any(x in p.parts for x in ('frozen_source','artifacts','trajectories')) or '-artifacts' in p.as_posix() or '/frozen/' in p.as_posix():continue
 try:d=json.loads(p.read_text())
 except (ValueError,UnicodeDecodeError,OSError,RecursionError):continue
 if not isinstance(d,dict):continue
 is_eval=p.name=='evaluation.json' and isinstance(d.get('final_score'),dict)
 is_run=(any(k in d for k in ('task_id','task','scenario')) and any(k in d for k in ('metrics','simulation','official_evaluation','official_reward','official_similarity','error','runtime_snapshot','calls')))
 if not (is_eval or is_run):continue
 row=make(p,d)
 if row and p.as_posix() not in seen:rows.append(row);seen.add(p.as_posix())
# The held-out selection includes paired initialization failures with no evaluator file.
selection=ROOT/'workplace_heldout_v1/selection.json'
if selection.exists():
 data=json.loads(selection.read_text())
 for task in data.get('heldout_tasks',[]):
  if not isinstance(task,str):continue
  for cond in ('history','skill'):
   path=ROOT/'workplace_heldout_v1'/task/cond/'evaluation.json'
   if not path.exists():rows.append({'task_id':task,'benchmark':'TheAgentCompany','benchmark_version':safe(data.get('benchmark_commit')) or 'see manifest','source_version':safe(data.get('frozen_code_commit')) or 'see manifest','architecture':cond,'condition':cond,'model':safe(data.get('evaluation_model')),'budget':safe(data.get('agent_call_budget')),'official_score':'not scored or unavailable','runtime_status':'setup_failed or unavailable','primary_failure':'environment initialization failure or missing evidence','secondary_failures':'unknown','first_failure_step':'setup, before official evaluation','supporting_log_reference':path.parent.as_posix()+'; results/workplace_heldout_v1/selection.json','confidence':'missing evaluator; exact cause requires setup logs','fix_status':'not determined','verification_status':'unscored'})
# Synthetic lifecycle and inspection conditions are not official benchmark results.
for name in ('context_lifecycle_probe_v01.json','context_lifecycle_extended_v01.json'):
 p=ROOT/'cross_benchmark'/name
 if not p.exists():continue
 for i,x in enumerate(json.loads(p.read_text()).get('records',[])):
  if not isinstance(x,dict) or not x.get('case'):continue
  rows.append({'task_id':safe(x['case']),'benchmark':'synthetic context probe','benchmark_version':'not applicable','source_version':'c840ef5','architecture':'runtime probe','condition':safe(x.get('condition')),'model':'gpt-6.2-sol','budget':'one decision plus conditional summary/retrieval','official_score':'not applicable','runtime_status':safe(x.get('outcome')),'primary_failure':'unknown; diagnostic case','secondary_failures':'not applicable','first_failure_step':'not independently annotated','supporting_log_reference':p.as_posix()+'#/records/'+str(i),'confidence':'synthetic fixture, not official task','fix_status':'not applicable','verification_status':'fixture-based check only'})

# Diagnostic trials, tracked separately from official-task scores.
for p in sorted((ROOT/'symbolic_selection').rglob('*.json')):
 if p.name=='summary.json':continue
 try:d=json.loads(p.read_text())
 except (ValueError,OSError):continue
 if not isinstance(d,dict) or not d.get('case_id'):continue
 mode=safe(d.get('mode') or d.get('condition') or p.parent.name);trial=safe(d.get('trial'));valid=d.get('computed_result_matches',d.get('answer_numeric_match'))
 rows.append({'task_id':safe(d['case_id']),'benchmark':'synthetic symbolic probe','benchmark_version':'not applicable','source_version':'see study manifest','architecture':'diagnostic probe','condition':mode+(' trial '+trial if trial else ''),'model':safe(d.get('model')) or 'see study manifest','budget':'see study','official_score':'not applicable','runtime_status':'not applicable','primary_failure':'unknown; diagnostic trial','secondary_failures':'not applicable','first_failure_step':'not independently annotated','supporting_log_reference':p.as_posix(),'confidence':'metadata only; synthetic trial','fix_status':'not applicable','verification_status':'computed-result match: '+str(valid) if isinstance(valid,bool) else 'not independently annotated'})
for p in sorted((ROOT/'state_sufficiency').glob('*.json')):
 if p.name=='summary.json':continue
 try:d=json.loads(p.read_text())
 except (ValueError,OSError):continue
 if not isinstance(d,dict) or not isinstance(d.get('decisions'),dict):continue
 for condition in d['decisions']:
  rows.append({'task_id':safe(d.get('case_id')),'benchmark':'synthetic state sufficiency probe','benchmark_version':'not applicable','source_version':'see study manifest','architecture':'diagnostic probe','condition':safe(condition),'model':safe(d.get('model')) or 'see study manifest','budget':'see study','official_score':'not applicable','runtime_status':'not applicable','primary_failure':'unknown; diagnostic trial','secondary_failures':'not applicable','first_failure_step':'not independently annotated','supporting_log_reference':p.as_posix()+'#/decisions/'+condition,'confidence':'metadata only; not official task','fix_status':'not applicable','verification_status':'see source diagnostic'})
for group in ('autonomous_transfer_','autonomous_inspection_'):
 for p in sorted((ROOT/'cross_benchmark').glob(group+'*.json')):
  if '-artifacts' in p.name:continue
  try:d=json.loads(p.read_text())
  except (ValueError,OSError):continue
  if not isinstance(d,dict) or not d.get('condition'):continue
  row={'task_id':group.rstrip('_'),'benchmark':'synthetic information access','benchmark_version':'not applicable','source_version':'c840ef5','architecture':'reactive diagnostic','condition':safe(d['condition']),'model':safe(d.get('model')),'budget':safe(d.get('budget')),'official_score':'not applicable','runtime_status':runtime(d),'primary_failure':'unknown; diagnostic case','secondary_failures':'not applicable','first_failure_step':'not independently annotated','supporting_log_reference':p.as_posix(),'confidence':'synthetic local fixture','fix_status':'not applicable','verification_status':'exact destination: '+str(d.get('destination_exact')) if group=='autonomous_transfer_' else 'exact answer: '+str(d.get('answer_exact'))}
  rows.append(row)

with open('research/task_failure_matrix.csv','w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=FIELDS);w.writeheader();w.writerows(rows)
print('Matrix condition records:',len(rows),'official-score-present:',sum(r['official_score'] not in ('not scored or unavailable','not applicable') for r in rows),'unknown or unreviewed primary:',sum('unknown' in r['primary_failure'] for r in rows))
