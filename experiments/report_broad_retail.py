"""Summarize only frozen sampled Sol runs; failures remain explicit."""
import json,statistics
from pathlib import Path
from experiments.report_frozen_matrix import reasoning
ROOT=Path('results/broad_retail')
def main():
 ids=json.loads(Path('results/frozen_a1_1/selection.json').read_text())['ids'];rows=[];records={}
 for arch in ('A0','A1'):
  for task in ids:
   path=ROOT/f'{arch}_{task}.json'
   if path.exists():records[(arch,task)]=json.loads(path.read_text())
  subset=[records[(arch,t)] for t in ids if (arch,t) in records];valid=[r for r in subset if r.get('metrics')];metrics=[r['metrics'] for r in valid]
  def avg(k):
   v=[m[k] for m in metrics if m.get(k) is not None];return round(statistics.mean(v),1) if v else None
  calls=sum(m.get('agent_calls') or 0 for m in metrics);input_tokens=sum(m.get('input_tokens') or 0 for m in metrics);output_tokens=sum(m.get('output_tokens') or 0 for m in metrics)
  rows.append({'architecture':'A1.1' if arch=='A1' else 'A0','expected':len(ids),'records':len(subset),'scored':sum(m.get('official_reward') is not None for m in metrics),'reward_1':sum(m.get('official_reward')==1 for m in metrics),'db_matches':sum(bool((r.get('db_check') or {}).get('db_match')) for r in valid),'input_tokens_total':input_tokens,'mean_input_per_task':avg('input_tokens'),'output_tokens_total':output_tokens,'model_calls':calls,'reasoning_tokens_reported':sum(reasoning(c) for r in valid for c in r.get('calls',[])),'mean_calls_per_task':avg('agent_calls'),'mean_input_per_call':round(input_tokens/calls,1) if calls else None,'mean_latency_seconds':avg('latency_seconds'),'tool_errors':sum(m.get('invalid_tool_results') or 0 for m in metrics),'invalid_decisions':sum(len(r.get('errors') or []) for r in valid) if arch=='A1' else None,'estimated_uncached_agent_cost':round((input_tokens*2+output_tokens*10)/1e6,6),'errors':[{'task_id':r['task_id'],'error':r['error']} for r in subset if r.get('error')]})
 paired=[{'task_id':t,'A0':records[('A0',t)].get('metrics',{}).get('official_reward'),'A1.1':records[('A1',t)].get('metrics',{}).get('official_reward')} for t in ids if ('A0',t) in records and ('A1',t) in records]
 result={'selection':json.loads(Path('results/frozen_a1_1/selection.json').read_text()),'summary':rows,'paired':paired};(ROOT/'summary.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
if __name__=='__main__':main()
