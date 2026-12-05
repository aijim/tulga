"""Summarize recorded agent usage without exposing private prompts or values."""
import csv,json
from pathlib import Path
root=Path('results/workplace_regression_20261205/runs')
fields=['task','condition','official','status','calls','input','cached','cache_write','output','reasoning','agent_estimated_usd','agent_seconds','runtime_action_starts','inspection_actions','binding_reference_decisions','procedure_output_reference_decisions','failed_actions']
rows=[]
for run in sorted(root.glob('*/*')):
 p=run/'trajectory.json';q=run/'inferences.json';ev=run/'official_evaluation.json'
 if not p.exists():continue
 t=json.loads(p.read_text()); inf=json.loads(q.read_text()) if q.exists() else [];u=[(x.get('response_snapshot') or {}).get('usage') or {} for x in inf]
 inp=sum(x.get('input_tokens',0) for x in u);out=sum(x.get('output_tokens',0) for x in u);cached=sum((x.get('input_tokens_details') or {}).get('cached_tokens',0) for x in u);write=sum((x.get('input_tokens_details') or {}).get('cache_write_tokens',0) for x in u);reason=sum((x.get('output_tokens_details') or {}).get('reasoning_tokens',0) for x in u)
 # Illustrated published rates used by preceding local studies; no claim of invoiced cost.
 price=((max(0,inp-cached-write)*2)+(cached*.2)+(write*2.5)+(out*10))/1_000_000
 timeline=t.get('runtime_snapshot',{}).get('agent_state',{}).get('__workplace_events__',{}).get('timeline',[]); started=[e for e in timeline if e.get('event')=='action_started'];inspect=sum(e.get('action')=='inspect_binding' for e in started)
 texts=[(x.get('response_snapshot') or {}).get('text','') for x in inf]; refs=sum('"$ref"' in x or '"$binding"' in x for x in texts); planrefs=sum('"$output"' in x for x in texts)
 errors=sum(e.get('event')=='action_failed' for e in timeline)
 score=json.loads(ev.read_text()).get('final_score',{}) if ev.exists() else {}; official=f"{score.get('result','?')}/{score.get('total','?')}"
 rows.append(dict(task=run.parent.name,condition=run.name,official=official,status=t.get('outcome',{}).get('status',t.get('error_type','unknown')),calls=len(inf),input=inp,cached=cached,cache_write=write,output=out,reasoning=reason,agent_estimated_usd=round(price,5),agent_seconds=round(t.get('elapsed_seconds',0),2),runtime_action_starts=len(started),inspection_actions=inspect,binding_reference_decisions=refs,procedure_output_reference_decisions=planrefs,failed_actions=errors))
for x in rows: print(' | '.join(str(x[k]) for k in fields))
dest=Path('research/benchmarks/workplace_regression_metrics.csv');dest.parent.mkdir(parents=True,exist_ok=True)
with dest.open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
