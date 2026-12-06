"""Offline, sanitized component estimates over recorded Stage 6 diagnostic prompts."""
import csv
import json
import socket
from collections import Counter
from pathlib import Path

socket.socket.connect = lambda *a, **k: (_ for _ in ()).throw(OSError('offline'))
import tiktoken

ROOT=Path('results/post_stage6_diagnostic_20_20261206')
OUTPUT=Path('research/post_stage6_context_metrics.csv')
ENC=tiktoken.get_encoding('o200k_base')
CASES=[('tau2',str(t),ROOT/'retail'/f'{t}_full_history_inferences.json') for t in (0,1,7,27,93)] + [('workplace',t,ROOT/'runs'/t/'R/inferences.json') for t in ('ds-fix-table-values-and-missing-answers','hr-check-attendance-multiple-days-department-with-chat')]

def text(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),default=str)
def tokens(value):return len(ENC.encode(text(value),disallowed_special=()))

def summarize(prompt):
 counts=Counter();counts['instruction']=tokens(prompt.get('instruction',''));counts['goal_constraints']=tokens([prompt.get('goal'),prompt.get('constraints')]);counts['actions']=tokens(prompt.get('available_actions',[]));binding_values=[];history_values=[]
 for b in prompt.get('bindings',[]):
  if not isinstance(b,dict):counts['binding_metadata']+=tokens(b);continue
  counts['binding_metadata']+=tokens({k:v for k,v in b.items() if k!='value'})
  if 'value' in b:
   counts['binding_values']+=tokens(b['value'])
   if b.get('complete') is True:binding_values.append(b['value'])
 for h in prompt.get('history',[]):
  if not isinstance(h,dict):counts['other_history']+=tokens(h);continue
  for key,val in h.items():
   if key in ('user_message','assistant_message'):cat='messages'
   elif key in ('result','event'):cat='history_results';history_values.append(val.get('value',val) if isinstance(val,dict) else val)
   elif key=='error':cat='errors'
   elif key in ('action','arguments','decision'):cat='prior_decisions'
   else:cat='other_history'
   counts[cat]+=tokens(val)
 for k,v in prompt.items():
  if k not in ('instruction','goal','constraints','available_actions','bindings','history'):counts['other']+=tokens({k:v})
 # A confirmed duplicate requires the exact same nontrivial JSON value in
 # a complete binding and a history result, with no recursive/fuzzy matching.
 by_value={text(x) for x in binding_values if len(text(x))>=40}
 counts['duplicate_pairs']=sum(text(x) in by_value for x in history_values)
 counts['duplicate_value_tokens']=sum(tokens(x) for x in history_values if text(x) in by_value)
 counts['estimated_prompt_total']=tokens(prompt)
 return counts

def main():
 output=[]
 for benchmark,task,path in CASES:
  entries=json.loads(path.read_text());agent=[r for r in entries if r.get('purpose')=='agent_decision']
  for index,entry in enumerate(agent):
   request=entry['request_snapshot'];p=json.loads(request['prompt']);m=summarize(p);u=(entry.get('response_snapshot') or {}).get('usage') or {}
   output.append({'benchmark':benchmark,'task':task,'agent_call_index':index,'record_id':entry['id'],'provider_input':u.get('input_tokens',''),'provider_output':u.get('output_tokens',''),**m})
 fields=['benchmark','task','agent_call_index','record_id','provider_input','provider_output','estimated_prompt_total','instruction','goal_constraints','actions','messages','history_results','binding_metadata','binding_values','prior_decisions','errors','other_history','other','duplicate_pairs','duplicate_value_tokens']
 with OUTPUT.open('w',newline='',encoding='utf-8') as f:
  writer=csv.DictWriter(f,fieldnames=fields,lineterminator='\n');writer.writeheader();writer.writerows(output)
 print('Wrote sanitized per-call estimates:',len(output),'calls across',len(CASES),'executions')
 for benchmark,task,_ in CASES:
  group=[x for x in output if x['benchmark']==benchmark and x['task']==task];print(benchmark,task,'calls',len(group),'first/last',group[0]['estimated_prompt_total'],group[-1]['estimated_prompt_total'],'catalog total',sum(x['actions'] for x in group),'binding values',sum(x.get('binding_values',0) for x in group),'history results',sum(x.get('history_results',0) for x in group),'exact duplicate payload pairs',sum(x['duplicate_pairs'] for x in group))
if __name__=='__main__':main()
