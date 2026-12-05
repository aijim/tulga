import json,hashlib
from pathlib import Path
P=Path('results/controlled_tau2_smoke_20261205_revised/0_compact_optional.json');d=json.loads(P.read_text());r=d['runtime_snapshot'];calls=d['calls'];bs={b['id']:b for b in r['bindings']+r['archived_bindings']};messages=d['simulation']['messages']; source={}
for i,m in enumerate(messages):
 for x in m.get('tool_calls',[]) or []:source[x['id']]=(x['name'],i)
receipts=r['receipts'];ins=r['agent_state']['__inspection_log__']
def serialized(v):return json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':'))
def eq(v,p):
 out=[]
 def visit(x,path):
  if type(x) is type(v) and x==v:out.append(path);return
  if isinstance(x,dict):
   for k,y in x.items():visit(y,path+'/'+str(k))
  elif isinstance(x,list):
   for i,y in enumerate(x):visit(y,path+'/'+str(i))
  elif isinstance(x,str) and isinstance(v,str) and len(v)>=5 and v in x:out.append(path+':substr')
 visit(p,'');return out
allhash=[]
for n,l in enumerate(ins,1):
 target=bs[l['binding']];v=target['value'];digest=hashlib.sha256(serialized(v).encode()).hexdigest()[:12]
 idx=next(i for i,c in enumerate(calls) if isinstance(c.get('output'),str) and json.loads(c['output']).get('name')=='inspect_binding' and json.loads(c['output'])['arguments']['binding']==l['binding'])
 rec=next(rec for rec in receipts.values() if rec.get('result',{}).get('execution_id')==l['execution_id']);result=rec['result']['value'];ret=result.get('value',result);name,msg=source.get(target['provenance'][0]['execution_id'],('unknown',None))
 prompt=calls[idx]['actual_prompt'];binding=next((b for b in prompt['bindings'] if b['id']==l['binding']),None)
 after=calls[idx+1]['actual_prompt'] if idx+1<len(calls) else {}
 sameframe= any(b.get('id')==l['binding'] for b in after.get('bindings',[]));
 follow=[]
 for j in range(idx+1,len(calls)):
  try:o=json.loads(calls[j]['output'])
  except:continue
  if o.get('kind')=='tool' and o.get('name')!='inspect_binding':follow.append(f"{j+1}:{o['name']}");break
 print(n,'call',idx+1,'id',l['binding'],'source',name,'message',msg,'version',target['version'],'size',len(json.dumps(v,ensure_ascii=False).encode()),'result_bytes',len(json.dumps(result,ensure_ascii=False).encode()),'operation',l['operation'],'path',l['options'].get('path'), 'samehash_prior', next((p for h,p in allhash if h==digest),'-'),'before_hits',eq(v,prompt),'next_hits',eq(ret,after),'same_scope_next',sameframe,'next_external',follow)
 allhash.append((digest,n))
