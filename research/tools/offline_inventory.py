import csv,json,pathlib,re,collections,os
root=pathlib.Path('results');rows=[];errors=[]
def safe(x):
 if isinstance(x,(str,int)) and not isinstance(x,bool):
  s=str(x)
  if len(s)<=150 and re.fullmatch(r'[A-Za-z0-9_.:/\[\]-]+',s) and '@' not in s:return s
 return ''
def score(d):
 m=d.get('metrics') if isinstance(d.get('metrics'),dict) else {};v=d.get('official_reward',m.get('official_reward'))
 if isinstance(v,(int,float)) and not isinstance(v,bool):return str(v)
 ev=d.get('official_evaluation') if isinstance(d.get('official_evaluation'),dict) else {}
 if isinstance(ev.get('success'),bool):return str(ev['success']).lower()
 fs=d.get('final_score') if isinstance(d.get('final_score'),dict) else {}
 if isinstance(fs.get('result'),(int,float)) and isinstance(fs.get('total'),(int,float)):return str(fs['result'])+'/'+str(fs['total'])
 if isinstance(d.get('official_similarity'),(int,float)):return str(d['official_similarity'])
 return ''
for p in sorted(root.rglob('*')):
 if not p.is_file():continue
 row={'path':p.as_posix(),'bytes':p.stat().st_size,'extension':p.suffix.lower(),'category':'file','task_id':'','condition':'','model':'','benchmark_version':'','source_version':'','budget':'','official_score':'','evidence':'','record_error':'','json_parse':'not_attempted'}
 if p.suffix.lower()=='.json':
  try:
   d=json.loads(p.read_text());row['json_parse']='ok';row['category']='json_list' if isinstance(d,list) else 'json_object' if isinstance(d,dict) else 'json_scalar'
   if isinstance(d,dict):
    row.update(task_id=safe(d.get('task_id',d.get('task',d.get('scenario','')))),condition=safe(d.get('reference_policy') or d.get('condition') or d.get('architecture') or d.get('mode')),model=safe(d.get('agent_model') or d.get('model')),benchmark_version=safe(d.get('benchmark_commit') or d.get('benchmark_version')),source_version=safe(d.get('tulga_commit') or d.get('source_commit')),budget=safe(d.get('inference_budget') or d.get('agent_call_budget') or d.get('max_steps')),official_score=score(d),record_error='yes' if d.get('error') else '')
    kinds=[]
    for label,keys in [('model_calls',('calls','agent_calls','auxiliary_calls')),('simulation',('simulation',)),('runtime_snapshot',('runtime_snapshot',)),('official_evaluator',('official_evaluation','final_score','official_reward','official_similarity')),('action_trace',('action_log','actions','events','history','evidence')),('condition_records',('records',)),('aggregate_metrics',('metrics',))]:
     if any(k in d for k in keys):kinds.append(label)
    row['evidence']='|'.join(kinds)
  except (ValueError,UnicodeDecodeError,OSError,RecursionError,MemoryError):row['json_parse']='failed';errors.append(p.as_posix())
 rows.append(row)
fields=['path','bytes','extension','category','task_id','condition','model','benchmark_version','source_version','budget','official_score','evidence','record_error','json_parse']
with open('research/log_inventory.csv','w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
print('Indexed files:',len(rows),'JSON parsed:',sum(r['json_parse']=='ok' for r in rows),'JSON parse failures:',len(errors),'rows with explicit official score:',sum(bool(r['official_score']) for r in rows))
for p in errors[:12]:print('Unparsed JSON:',p)
