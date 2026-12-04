"""Independently compare selected references with official delegated tool arguments."""
import hashlib,json
from pathlib import Path

def canonical(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'))
def digest(x):return hashlib.sha256(canonical(x).encode()).hexdigest()
def verify(path):
 d=json.loads(Path(path).read_text());snap=d.get('runtime_snapshot',{});bindings={b['id']:b for b in snap.get('bindings',[])+snap.get('archived_bindings',[])}
 official=[]
 for message in d.get('simulation',{}).get('messages',[]):
  if message.get('role')=='assistant':
   for call in message.get('tool_calls') or []:official.append({'name':call['name'],'arguments':call['arguments'],'used':False})
 def hydrate(value):
  if isinstance(value,list):return [hydrate(x) for x in value]
  if isinstance(value,dict):
   if set(value)=={'$ref'}:
    ref=value['$ref'];b=bindings[ref['binding']]
    if b.get('storage') not in ('inline',None):raise ValueError('non-inline snapshot binding requires artifact access')
    v=b['value']
    for p in ref['path']:v=v[p]
    return v
   return {k:hydrate(v) for k,v in value.items()}
  return value
 result={'selected_references':0,'verified_action_calls':0,'verified_reference_values':0,'mismatched_calls':0,'unverifiable_calls':0}
 for trace in d.get('calls',[]):
  for event in trace.get('delegation_events',[]):
   count=event.get('reference_count',0)
   if not count:continue
   result['selected_references']+=count
   try:
    decision=json.loads(trace['output']);raw=json.loads(decision['arguments']['arguments_json']);expected=hydrate(raw)
    match=next(x for x in official if not x['used'] and x['name']==event['action'] and digest(x['arguments'])==event['argument_sha256'])
    match['used']=True
    if expected!=match['arguments']:result['mismatched_calls']+=1
    else:result['verified_action_calls']+=1;result['verified_reference_values']+=count
   except (KeyError,IndexError,ValueError,StopIteration,TypeError):result['unverifiable_calls']+=1
 return result
if __name__=='__main__':
 for tid in ('0','1','10'):
  p=f'results/cross_benchmark/tau2_binding_{tid}_reference_contract.json';print(tid,json.dumps(verify(p)))
