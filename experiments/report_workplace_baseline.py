"""Summarize history baseline and previously frozen runtime runs."""
import json
from pathlib import Path
names=['pm-send-hello-message','admin-make-spreadsheet','admin-ask-for-meeting-feedback','admin-collect-requests-and-compute-total-price','ds-merge-multiple-sheets']
root=Path('results/workplace_baseline');rows=[]
w1={x['task']:x for x in json.load(open('results/workplace_five/summary.json'))}
for name in names:
 p=root/name;row={'task':name,'W1':w1[name]}
 if not (p/'trace.json').exists():row['W0']={'status':'missing'};rows.append(row);continue
 r=json.loads((p/'trace.json').read_text());e=json.loads((p/'evaluation.json').read_text()) if (p/'evaluation.json').exists() else None;calls=r.get('calls',[]);i=sum((x.get('usage') or {}).get('prompt_tokens',0) for x in calls);o=sum((x.get('usage') or {}).get('completion_tokens',0) for x in calls)
 row['W0']={'status':(r.get('outcome') or {}).get('status','error'),'reason':(r.get('outcome') or {}).get('reason',r.get('error')),'official_score':e.get('final_score') if e else None,'agent_calls':len(calls),'input_tokens':i,'output_tokens':o,'reasoning_tokens':sum(c.get('reasoning_tokens') or 0 for c in calls),'elapsed_seconds':r.get('elapsed_seconds'),'estimated_agent_cost_uncached':round((i*2+o*10)/1e6,4),'actions':len(r.get('actions',[])),'external_failures':sum(x.get('result',{}).get('status')=='failed' for x in r.get('actions',[])),'errors':r.get('errors',[]),'normalizations':len(r.get('normalizations',[]))}
 rows.append(row)
(root/'summary.json').write_text(json.dumps(rows,indent=2,ensure_ascii=False)+'\n');print(json.dumps(rows,indent=2,ensure_ascii=False))
