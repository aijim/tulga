"""Offline audit of recorded, redacted model-call contexts; no API calls."""
import json
from collections import defaultdict
from pathlib import Path
import tiktoken

root=Path('results/workplace_heldout_v1');rows=json.loads((root/'metrics.json').read_text());enc=tiktoken.get_encoding('cl100k_base');totals=defaultdict(lambda:{'calls':0,'billed_input':0,'billed_output':0,'estimated_prompt':0,'components':defaultdict(int)})
per_task=[]
for record in rows:
 if not record.get('score'):continue
 p=root/record['task']/record['mode'];file=p/('trace.json' if record['mode']=='history' else 'resume.json' if (p/'resume.json').exists() else 'start.json');raw=json.loads(file.read_text())
 traces=raw.get('calls',[]) if record['mode']=='history' else raw.get('runtime_snapshot',{}).get('agent_state',{}).get('__skills__',{}).get('traces',[])
 local=defaultdict(lambda:{'calls':0,'input':0,'output':0})
 for trace in traces:
  kind='history_decision' if record['mode']=='history' else trace.get('purpose','unknown');usage=trace.get('usage') or {};group=totals[kind];group['calls']+=1;group['billed_input']+=usage.get('input_tokens') or 0;group['billed_output']+=usage.get('output_tokens') or 0
  local[kind]['calls']+=1;local[kind]['input']+=usage.get('input_tokens') or 0;local[kind]['output']+=usage.get('output_tokens') or 0
  prompt=trace.get('prompt')
  if isinstance(prompt,dict):
   group['estimated_prompt']+=len(enc.encode(json.dumps(prompt,ensure_ascii=False,default=str)))
   for key,value in prompt.items():group['components'][key]+=len(enc.encode(json.dumps(value,ensure_ascii=False,default=str)))
 per_task.append({'task':record['task'],'mode':record['mode'],'purposes':dict(local)})
result={'totals':dict(totals),'per_task':per_task,'estimation':'cl100k_base on redacted saved JSON; field estimates are non-additive, are not provider-billed counts, and can differ greatly from the deployed model tokenizer.'}
(root/'context_purpose_audit.json').write_text(json.dumps(result,indent=2)+'\n');print('scored records:',len(per_task));print('purposes:',{k:(v['calls'],v['billed_input'],v['billed_output']) for k,v in totals.items()})
