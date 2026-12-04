"""Summarize frozen workplace task records, retaining incomplete/failed runs."""
import json
from collections import Counter
from pathlib import Path
import tiktoken
root=Path('results/workplace_five');enc=tiktoken.get_encoding('o200k_base')
tasks=['pm-send-hello-message','admin-make-spreadsheet','admin-ask-for-meeting-feedback','admin-collect-requests-and-compute-total-price','ds-merge-multiple-sheets']
rows=[]
for name in tasks:
 p=root/name;trace=p/'trace.json';row={'task':name}
 if not trace.exists():
  row['status']='missing';row['init_exit']=(root/(name+'_init.exit')).read_text().strip() if (root/(name+'_init.exit')).exists() else None;rows.append(row);continue
 r=json.loads(trace.read_text());s=json.loads((p/'snapshot.json').read_text());calls=r.get('calls',[]);pending=s['agent_state'].get('__skills__',{}).get('pending',{});memory=s['agent_state'].get('__a3__',{});life=r.get('lifecycle',[]);result=p/'evaluation.json';eval=json.loads(result.read_text()) if result.exists() else None
 inputs=sum((c.get('usage') or {}).get('prompt_tokens',0) for c in calls);outputs=sum((c.get('usage') or {}).get('completion_tokens',0) for c in calls)
 row.update(status=r.get('outcome',{}).get('status','error'),reason=r.get('outcome',{}).get('reason',r.get('error')),official_score=eval.get('final_score') if eval else None,evaluator_exit=(p/'evaluator.exit').read_text().strip() if (p/'evaluator.exit').exists() else None,agent_calls=len(calls),calls_by_purpose=dict(Counter(c.get('kind') for c in calls)),input_tokens=inputs,output_tokens=outputs,reasoning_tokens=sum(c.get('reasoning_tokens') or 0 for c in calls),elapsed_seconds=r.get('elapsed_seconds'),estimated_agent_cost_uncached=round((inputs*2+outputs*10)/1e6,4),actions=dict(Counter(x['action'] for x in pending.values())),external_failures=sum(x.get('status')=='failed' for x in pending.values()),waiting=sum(x.get('status')=='waiting' for x in pending.values()),frames_created=sum(x.get('event')=='created' for x in life),frames_completed=sum(x.get('event')=='completed' for x in life),exported_bindings=sum(len(x.get('outputs',[])) for x in life if x.get('event')=='completed'),archived_history_tokens_estimate=sum(len(enc.encode(json.dumps(v,ensure_ascii=False))) for v in memory.get('archived_messages',{}).values()),archive_retrievals=sum(x.get('event')=='archive_retrieved' for x in life),skills=r.get('skills',[]),normalizations=len(r.get('normalizations',[])),errors=r.get('errors',[]),root_status=s['frames']['tau']['status'])
 rows.append(row)
(root/'summary.json').write_text(json.dumps(rows,indent=2,ensure_ascii=False)+'\n');print(json.dumps(rows,indent=2,ensure_ascii=False))
