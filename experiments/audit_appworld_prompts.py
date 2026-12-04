"""Offline component estimates; outputs counts, never prompt contents."""
import json
from pathlib import Path
import tiktoken

enc=tiktoken.get_encoding('cl100k_base')
def count(value):return len(enc.encode(json.dumps(value,ensure_ascii=False,default=str)))
def main():
 files=['appworld_t1_retest2.json','appworld_second_t1_rate_retest.json']
 for name in files:
  d=json.loads((Path('results/cross_benchmark')/name).read_text())
  traces=d['runtime_snapshot']['agent_state']['__flat_reactive__']['task']['traces']
  totals={k:0 for k in ('catalog','catalog_schema','catalog_other','instruction','goal','constraints','bindings','history','provider_input','provider_output','binding_values','binding_metadata','history_results','history_other')}
  for t in traces:
   p=t['prompt'];actions=p['available_actions'];totals['catalog']+=count(actions)
   for action in actions:
    description=action.get('description','');delimiter=' Supply arguments_json as an object matching this API schema: '
    prefix,sep,schema=description.partition(delimiter)
    totals['catalog_schema']+=count(schema) if sep else 0
    totals['catalog_other']+=count({**action,'description':prefix})
   for k in ('instruction','goal','constraints','bindings','history'):totals[k]+=count(p[k])
   for b in p['bindings']:
    totals['binding_values']+=count({k:v for k,v in b.items() if k in ('value','preview','projection')})
    totals['binding_metadata']+=count({k:v for k,v in b.items() if k not in ('value','preview','projection')})
   for h in p['history']:
    totals['history_results']+=count({k:v for k,v in h.items() if k in ('result','event')})
    totals['history_other']+=count({k:v for k,v in h.items() if k not in ('result','event')})
   usage=t.get('usage') or {};totals['provider_input']+=usage.get('input_tokens') or 0;totals['provider_output']+=usage.get('output_tokens') or 0
  print(name,'calls',len(traces),json.dumps(totals,sort_keys=True))
if __name__=='__main__':main()
