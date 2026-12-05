"""Summarize immutable model usage and official scores for workplace modes."""
import csv,json
from pathlib import Path
root=Path('results/workplace_modes_20261205/runs');fields=['task','mode','score','state','agent_calls','completed_model_calls','failed_model_calls','input_tokens','cached_input','cache_write','output_tokens','reasoning_tokens','planning_input','interpretation_input','planning_calls','interpretation_calls','agent_estimate_usd','elapsed_seconds','action_starts','action_failures','plan_max_active','error']
rows=[]
for p in sorted(root.glob('*/*')):
 t=p/'trajectory.json';q=p/'inferences.json';o=p/'official_evaluation.json'
 if not t.exists():continue
 tr=json.loads(t.read_text()); inf=json.loads(q.read_text()) if q.exists() else []; data=[]
 for x in inf:
  u=(x.get('response_snapshot') or {}).get('usage') or {}; d=u.get('input_tokens_details') or {};z=u.get('output_tokens_details') or {}
  data.append({'purpose':x['purpose'],'input':u.get('input_tokens') or 0,'cached':d.get('cached_tokens') or 0,'write':d.get('cache_write_tokens') or 0,'output':u.get('output_tokens') or 0,'reason':z.get('reasoning_tokens') or 0})
 total=lambda key:sum(x[key] for x in data);i=total('input');ca=total('cached');w=total('write');out=total('output');
 # Price table local to the experiment, excludes NPC and official evaluator inference.
 price=sum(((x['input']-x['cached']-x['write'])*(4 if x['input']>272000 else 2)+x['cached']*(.2 if x['input']>272000 else .1)+x['write']*(5 if x['input']>272000 else 2.5)+x['output']*(15 if x['input']>272000 else 10))/1e6 for x in data)
 actions=tr.get('runtime_snapshot',{}).get('agent_state',{}).get('__workplace_events__',{}).get('timeline',[]);skills=tr.get('runtime_snapshot',{}).get('agent_state',{}).get('__skills__',{});ev=json.loads(o.read_text()) if o.exists() else {};score=ev.get('final_score',{})
 row={'task':p.parent.name,'mode':p.name,'score':f"{score.get('result','?')}/{score.get('total','?')}",'state':tr.get('outcome',{}).get('status',tr.get('error_type','unknown')),'agent_calls':len(inf),'completed_model_calls':sum(x.get('status')=='completed' for x in inf),'failed_model_calls':sum(x.get('status')=='error' for x in inf),'input_tokens':i,'cached_input':ca,'cache_write':w,'output_tokens':out,'reasoning_tokens':total('reason'),'planning_input':sum(x['input'] for x in data if x['purpose']=='procedural_plan'),'interpretation_input':sum(x['input'] for x in data if x['purpose']=='semantic_interpretation'),'planning_calls':sum(x['purpose']=='procedural_plan' for x in data),'interpretation_calls':sum(x['purpose']=='semantic_interpretation' for x in data),'agent_estimate_usd':round(price,5),'elapsed_seconds':round(tr.get('elapsed_seconds',0),2),'action_starts':sum(x.get('event')=='action_started' for x in actions),'action_failures':sum(x.get('event')=='action_failed' for x in actions),'plan_max_active':skills.get('plan_metrics',{}).get('workplace',{}).get('max_active_steps',''),'error':tr.get('error_type','')};rows.append(row)
outpath=Path('research/benchmarks/workplace_modes_metrics.csv');outpath.parent.mkdir(parents=True,exist_ok=True)
with outpath.open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
for x in rows:print(' | '.join(str(x[k]) for k in fields))
