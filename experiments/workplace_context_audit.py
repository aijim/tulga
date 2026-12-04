"""Offline token accounting of frozen prompt records; components are estimates."""
import collections,csv,hashlib,json
from pathlib import Path
import tiktoken
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
root=Path('results/workplace_five');out=Path('results/workplace_context_audit');out.mkdir(parents=True,exist_ok=True);enc=tiktoken.get_encoding('o200k_base')
names=['pm-send-hello-message','admin-make-spreadsheet','admin-ask-for-meeting-feedback','admin-collect-requests-and-compute-total-price','ds-merge-multiple-sheets']
def tokens(v):return len(enc.encode(json.dumps(v,ensure_ascii=False,default=str)))
def classify(name):
 if name.startswith('browser_'):return 'browser'
 if name=='service_request':return 'service'
 if name in ('read_pdf','read_file'):return 'document'
 if name in ('download_file','write_file','write_spreadsheet'):return 'file_actions'
 return 'other'
rows=[]
for name in names:
 r=json.loads((root/name/'trace.json').read_text());s=r['runtime_snapshot'];pending=s['agent_state'].get('__skills__',{}).get('pending',{});action={v['binding']:v['action'] for v in pending.values()};action_by_id={k:v['action'] for k,v in pending.items()}
 for idx,c in enumerate(r['calls'],1):
  p=c['prompt'];ctx=p.get('active_context') or {};bindings=ctx.get('bindings') or [];history=p.get('local_history') or []
  row={'task':name,'step':idx,'reported_input':(c.get('usage') or {}).get('prompt_tokens'),'estimated_full':tokens(p),'instruction':tokens(p.get('instruction','')),'policy':tokens(p.get('policy','')),'tools':tokens(p.get('native_actions',[])),'root_goal':tokens(p.get('root_goal','')),'user_interactions':tokens(p.get('user_interactions',[])),'local_history':tokens(history),'task_contract':tokens(p.get('task_contract',{})),'archived_frames':tokens(p.get('archived_frames',[])),'task_state_other':tokens({k:v for k,v in ctx.items() if k!='bindings'}),'binding_metadata':tokens([{k:v for k,v in b.items() if k!='value'} for b in bindings]),'binding_count':len(bindings)}
  for typ in ('browser','service','document','file_actions','other'):row['binding_'+typ]=sum(tokens(b.get('value')) for b in bindings if classify(action.get(b.get('id'),''))==typ)
  duplicates=0;seen=set()
  for b in bindings:
   serial=json.dumps(b.get('value'),ensure_ascii=False,sort_keys=True,default=str);h=hashlib.sha256(serial.encode()).digest()
   if h in seen:duplicates+=tokens(b.get('value'))
   else:seen.add(h)
  row['binding_duplicate_values']=duplicates;row['history_tool_results']=sum(tokens(x.get('content')) for x in history if x.get('role')=='tool');row['history_binding_references']=sum(1 for x in history if x.get('role')=='tool' and str(x.get('content','')).startswith('Result is stored in binding '));row['history_raw_tool_results']=sum(1 for x in history if x.get('role')=='tool' and not str(x.get('content','')).startswith('Result is stored in binding '));rows.append(row)
with (out/'invocations.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
cols=['instruction','policy','tools','root_goal','user_interactions','local_history','task_contract','archived_frames','task_state_other','binding_metadata','binding_browser','binding_service','binding_document','binding_file_actions','binding_other']
summary={}
for n in names:
 a=[x for x in rows if x['task']==n];summary[n]={'calls':len(a),'reported_input_total':sum(x['reported_input'] or 0 for x in a),'estimated_full_total':sum(x['estimated_full'] for x in a),'estimated_component_totals':{k:sum(x[k] for x in a) for k in cols},'first_prompt_estimate':a[0]['estimated_full'],'last_prompt_estimate':a[-1]['estimated_full'],'max_prompt_estimate':max(x['estimated_full'] for x in a),'max_binding_count':max(x['binding_count'] for x in a),'duplicate_binding_value_token_estimate':sum(x['binding_duplicate_values'] for x in a),'raw_tool_result_occurrences_in_history':sum(x['history_raw_tool_results'] for x in a),'binding_reference_occurrences_in_history':sum(x['history_binding_references'] for x in a)}
(out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
fig,ax=plt.subplots(figsize=(10,5))
for n in names:
 a=[x for x in rows if x['task']==n];ax.plot([x['step'] for x in a],[x['estimated_full'] for x in a],marker='.',label=n)
ax.set(xlabel='Model invocation',ylabel='Locally estimated input tokens',title='Workplace prompt growth (o200k_base)');ax.legend(fontsize=7);fig.tight_layout();fig.savefig(out/'prompt_growth.png',dpi=140);plt.close(fig)
print('invocations',len(rows),'reported_input',sum(x['reported_input'] or 0 for x in rows),'estimated_input',sum(x['estimated_full'] for x in rows))
