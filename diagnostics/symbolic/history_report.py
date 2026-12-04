"""Summarize completed history pilot records without altering the raw records."""
import json,glob,statistics
from tau2.data_model.message import Message
from pydantic import TypeAdapter
from experiments.history_bindings import identifier_capture

def main():
 adapter=TypeAdapter(Message);out=[]
 for c in ('H1','H2','H3'):
  rs=[json.load(open(x)) for x in sorted(glob.glob('results/history_bindings/'+c+'_*.json'))];valid=[r for r in rs if 'metrics' in r]
  if not valid:continue
  metrics=[r['metrics'] for r in valid];capture=[identifier_capture([adapter.validate_python(m) for m in r['simulation']['messages']],r['action_log']) for r in valid]
  mean=lambda k:round(statistics.mean(m[k] for m in metrics if m.get(k) is not None),1) if any(m.get(k) is not None for m in metrics) else None
  out.append({'condition':c,'completed':len(valid),'errors':len(rs)-len(valid),'official_successes':sum(m.get('official_reward')==1 for m in metrics),'db_successes':sum(m.get('db_check',{}).get('db_match') is True for m in metrics if m.get('db_check')),'nl_reward_components':[(m.get('reward_breakdown') or {}).get('NL_ASSERTION') for m in metrics], 'mean_input_tokens':mean('input_tokens'),'mean_output_tokens':mean('output_tokens'),'mean_calls':mean('agent_calls'),'mean_latency_seconds':mean('latency_seconds'),'bound_outputs':sum(m['successful_tool_outputs_bound'] for m in metrics),'exact_outputs':sum(m['exact_tool_outputs_preserved'] for m in metrics),'identifier_occurrences':sum(x['identifier_field_occurrences'] for x in capture),'identifiers_in_exact_outputs':sum(x['in_exactly_preserved_outputs'] for x in capture)})
 open('results/history_bindings/summary.json','w').write(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
if __name__=='__main__':main()
