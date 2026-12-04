"""Summarize completed frozen benchmark records without mixing setup failures."""
import json,statistics
from pathlib import Path
ROOT=Path('results/frozen_matrix_matched');MODELS=('mini','sol','astra');ARCH=('A0','A1')
def reasoning(c):
 direct=c.get('reasoning_tokens')
 if direct is not None:return direct
 usage=c.get('usage') or {};detail=usage.get('completion_tokens_details') or {}
 output=c.get('output');output=output if isinstance(output,dict) else {}
 raw=(output.get('raw_data') or {}).get('usage') or {}
 return detail.get('reasoning_tokens') or (raw.get('completion_tokens_details') or {}).get('reasoning_tokens') or 0
def binding_integrity(record):
 snapshot=record.get('runtime_snapshot') or {};items={x['id']:x for x in snapshot.get('bindings',[])+snapshot.get('archived_bindings',[])}
 pending=((snapshot.get('agent_state') or {}).get('__skills__') or {}).get('pending',{})
 exact=total=0
 for p in pending.values():
  if p.get('status')!='completed':continue
  binding=items.get(p.get('binding'))
  if not binding:continue
  try:value=json.loads(p['content'])
  except (TypeError,ValueError):value=p.get('content')
  total+=1;exact+=binding.get('value')==value
 return exact,total
def main():
 rows=[]
 rates={'mini':(.4,1.6),'sol':(2,10),'astra':(8,40)}
 for arch in ARCH:
  for label in MODELS:
   records=[]
   for i in range(5):
    path=ROOT/f'{arch}_{label}_{i}.json'
    if path.exists():records.append(json.loads(path.read_text()))
   valid=[r for r in records if r.get('metrics')];fails=[r for r in records if r.get('error')]
   usage=[r['metrics'] for r in valid];calls=[c for r in valid for c in r.get('calls',[])];n=len(valid)
   def mean(key):
    values=[x[key] for x in usage if x.get(key) is not None];return round(statistics.mean(values),1) if values else None
   rows.append({'arch':arch,'model':label,'records':len(records),'completed':n,'errors':[r['error'] for r in fails],'success':sum(x.get('official_reward')==1 for x in usage),'mean_calls':mean('agent_calls'),'mean_prompt_tokens_per_call':round(sum((x.get('input_tokens') or 0) for x in usage)/sum((x.get('agent_calls') or 0) for x in usage),1) if sum((x.get('agent_calls') or 0) for x in usage) else None,'db_successes':sum(bool((r.get('db_check') or {}).get('db_match')) for r in valid),'nl_reward_components':{r['task_id']:(r.get('reward_breakdown') or {}).get('NL_ASSERTION') for r in valid},'mean_input_tokens':mean('input_tokens'),'mean_output_tokens':mean('output_tokens'),'mean_latency':mean('latency_seconds'),'exact_bound_results':sum(binding_integrity(r)[0] for r in valid) if arch=='A1' else None,'bound_results_checked':sum(binding_integrity(r)[1] for r in valid) if arch=='A1' else None,'invalid_decisions':sum(len(r.get('errors') or []) for r in valid) if arch=='A1' else None,'tool_errors':sum(x.get('invalid_tool_results',0) for x in usage),'reasoning_tokens_reported':sum(reasoning(c) for c in calls),'reasoning_usage_availability':'not fully verified','estimated_uncached_agent_cost_total':round(sum(((x.get('input_tokens') or 0)*rates[label][0]+(x.get('output_tokens') or 0)*rates[label][1])/1000000 for x in usage),6),'estimated_cost_per_success':round(sum(((x.get('input_tokens') or 0)*rates[label][0]+(x.get('output_tokens') or 0)*rates[label][1])/1000000 for x in usage)/sum(x.get('official_reward')==1 for x in usage),6) if any(x.get('official_reward')==1 for x in usage) else None,'task_rewards':{r['task_id']:r['metrics']['official_reward'] for r in valid}})
 (ROOT/'summary.json').write_text(json.dumps(rows,indent=2));print(json.dumps(rows,indent=2))
if __name__=='__main__':main()
