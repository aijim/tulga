"""Summarize W2 artifact/view usage and compare frozen W0/W1 results."""
import collections,json
from pathlib import Path
from runtime.artifacts import FileArtifactStore
from runtime.unified import TaskRuntime
names=['pm-send-hello-message','admin-make-spreadsheet','admin-ask-for-meeting-feedback','admin-collect-requests-and-compute-total-price','ds-merge-multiple-sheets'];root=Path('results/workplace_w2');w0={x['task']:x['W0'] for x in json.load(open('results/workplace_baseline/summary.json'))};w1={x['task']:x for x in json.load(open('results/workplace_five/summary.json'))};rows=[]
for name in names:
 p=root/name;row={'task':name,'W0':w0[name],'W1':w1[name]}
 if not (p/'trace.json').exists():row['W2']={'status':'missing'};rows.append(row);continue
 r=json.loads((p/'trace.json').read_text());s=r.get('runtime_snapshot') or {};calls=r.get('calls',[]);pending=(s.get('agent_state',{}).get('__skills__') or {}).get('pending',{});bindings=s.get('bindings',[])+s.get('archived_bindings',[]);views=s.get('agent_state',{}).get('__artifact_views__',[]);cfg=s.get('artifact_config');refs={b['artifact_ref'] for b in bindings if b.get('storage')=='artifact' and b.get('artifact_ref')};checked=0;integrity_errors=[]
 if cfg:
  store=FileArtifactStore(cfg['root'])
  for ref in refs:
   try:store.get(ref);checked+=1
   except Exception as exc:integrity_errors.append(type(exc).__name__+': '+str(exc))
 preserved=0;checked_results=0;missing_results=0;restore_error=None
 try:
  restored=TaskRuntime.load(p/'snapshot.json')
  for result in pending.values():
   if result.get('status')!='completed':continue
   bid=result.get('binding')
   try:
    actual=restored.store.get_binding(bid) if bid in restored.store._bindings else restored.store.archived(bid)
   except KeyError:
    missing_results+=1;continue
   try:expected=json.loads(result['content'])
   except (TypeError,ValueError):expected=result.get('content')
   checked_results+=1;preserved+=actual.value==expected
 except Exception as exc:restore_error=type(exc).__name__+': '+str(exc)
 e=json.loads((p/'evaluation.json').read_text()) if (p/'evaluation.json').exists() else None;i=sum((c.get('usage') or {}).get('prompt_tokens',0) for c in calls);o=sum((c.get('usage') or {}).get('completion_tokens',0) for c in calls);life=r.get('lifecycle',[])
 row['W2']={'status':(r.get('outcome') or {}).get('status','error'),'reason':(r.get('outcome') or {}).get('reason',r.get('error')),'official_score':e.get('final_score') if e else None,'calls':len(calls),'input_tokens':i,'output_tokens':o,'reasoning_tokens':sum(c.get('reasoning_tokens') or 0 for c in calls),'mean_prompt_tokens':round(i/len(calls),1) if calls else None,'elapsed_seconds':r.get('elapsed_seconds'),'estimated_agent_cost_uncached':round((i*2+o*10)/1e6,4),'artifact_count':len(refs),'artifact_bytes':sum(x.stat().st_size for x in (p/'artifacts').glob('*.json')) if (p/'artifacts').exists() else 0,'artifact_integrity_checked':checked,'artifact_integrity_errors':integrity_errors,'restored_result_checks':{'exact':preserved,'checked':checked_results,'missing_bindings':missing_results,'restore_error':restore_error},'views':dict(collections.Counter(v['view'] for call in views for v in call)),'actions':dict(collections.Counter(x['action'] for x in pending.values())),'inspection_operations':dict(collections.Counter(x['operation'] for x in s.get('agent_state',{}).get('__inspection_log__',[]))),'inspection_attempts':sum(x['action']=='inspect_binding' for x in pending.values()),'inspection_failures':sum(x['action']=='inspect_binding' and x['status']=='failed' for x in pending.values()),'external_failures':sum(x['status']=='failed' for x in pending.values()),'frames_created':sum(x.get('event')=='created' for x in life),'frames_completed':sum(x.get('event')=='completed' for x in life),'exported_bindings':sum(len(x.get('outputs',[])) for x in life if x.get('event')=='completed'),'archive_retrievals':sum(x.get('event')=='archive_retrieved' for x in life),'skills':r.get('skills',[]),'normalizations':len(r.get('normalizations',[])),'errors':r.get('errors',[]),'context_misses':'not independently annotated'};rows.append(row)
(root/'summary.json').write_text(json.dumps(rows,indent=2,ensure_ascii=False)+'\n');print(json.dumps(rows,indent=2,ensure_ascii=False))
