"""Report only actual paired records; preserve all run-level evidence."""
import json, statistics
from pathlib import Path
from experiments.report_frozen_matrix import binding_integrity, reasoning
ROOT=Path('results/python_context_comparison')
def main():
 rows=[]
 for cond in ('J','P'):
  records=[json.loads(p.read_text()) for p in sorted(ROOT.glob(cond+'_*.json'))]
  good=[r for r in records if r.get('metrics')]
  ms=[r['metrics'] for r in good]
  def mean(key):
   vals=[m[key] for m in ms if m.get(key) is not None]
   return round(statistics.mean(vals),2) if vals else None
  calls=[c for r in good for c in r.get('calls',[])]
  rows.append({'condition':cond,'runs':len(records),'evaluated':len(good),'run_errors':{r['task_id']:r.get('error') for r in records if r.get('error')},'success':sum(m.get('official_reward')==1 for m in ms),'mean_input_tokens':mean('input_tokens'),'mean_output_tokens':mean('output_tokens'),'mean_calls':mean('agent_calls'),'mean_latency_seconds':mean('latency_seconds'),'tool_errors':sum(m.get('invalid_tool_results',0) for m in ms),'rejected_decisions':sum(len(r.get('errors') or []) for r in good),'binding_checks':list(map(sum,zip(*(binding_integrity(r) for r in good)))) if good else [0,0],'reasoning_tokens_reported':sum(reasoning(c) for c in calls),'tasks':{r['task_id']:{'reward':r['metrics']['official_reward'],'input_tokens':r['metrics']['input_tokens'],'output_tokens':r['metrics']['output_tokens'],'calls':r['metrics']['agent_calls'],'tool_errors':r['metrics']['invalid_tool_results'],'reward_breakdown':r.get('reward_breakdown')} for r in good}})
 (ROOT/'summary.json').write_text(json.dumps(rows,indent=2)+'\n');print(json.dumps(rows,indent=2))
if __name__=='__main__':main()
