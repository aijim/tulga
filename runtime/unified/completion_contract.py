"""Deterministic completion preflight; semantic goal satisfaction remains external."""
from agent.validator import validate_value

def validate_contract(runtime,frame,contract):
 if not isinstance(contract,dict) or set(contract)-{'outputs','checks'}:raise ValueError('invalid completion contract')
 outputs=contract.get('outputs',[]);checks=contract.get('checks',[])
 if not isinstance(outputs,list) or len(set(outputs))!=len(outputs):raise ValueError('invalid outputs')
 for bid in outputs:
  b=runtime.retrieve_binding(frame,bid)
  if b.scope!=frame or b.resolution!='resolved' or b.validity!='valid':raise ValueError('output must be local, valid and resolved')
 for check in checks:
  kind=check.get('kind');bid=check.get('binding')
  if kind=='action_completed':
   p=runtime.agent_state.get('__skills__',{}).get('pending',{}).get(check.get('execution_id'))
   if not p or p.get('frame')!=frame or p.get('status')!='completed':raise ValueError('action not completed')
   continue
  b=runtime.retrieve_binding(frame,bid)
  if b.resolution!='resolved' or b.validity!='valid':raise ValueError('binding not valid and resolved')
  if kind=='type':validate_value(check['type'],b.value)
  elif kind in ('field_exists','equals'):
   value=b.value
   for part in check.get('path',[]):
    if isinstance(value,dict) and isinstance(part,str) and part in value:value=value[part]
    elif isinstance(value,list) and type(part) is int and 0<=part<len(value):value=value[part]
    else:raise ValueError('field not found')
   if kind=='equals' and (type(value) is not type(check.get('value')) or value!=check.get('value')):raise ValueError('value mismatch')
  elif kind!='resolved':raise ValueError('unknown check')
 return outputs
