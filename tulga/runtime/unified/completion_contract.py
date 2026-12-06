"""Deterministic completion preflight; semantic goal satisfaction remains external."""
from tulga.agent.validator import validate_value

def validate_contract(runtime,frame,contract):
 if not isinstance(contract,dict) or set(contract)-{'outputs','checks'}:raise ValueError('invalid completion contract')
 outputs=contract.get('outputs',[]);checks=contract.get('checks',[])
 if not isinstance(outputs,list) or any(not isinstance(x,str) or not x for x in outputs) or len(set(outputs))!=len(outputs):raise ValueError('invalid outputs')
 if not isinstance(checks,list) or any(not isinstance(x,dict) for x in checks):raise ValueError('invalid checks')
 for bid in outputs:
  b=runtime.retrieve_binding(frame,bid)
  if b.scope!=frame or b.resolution!='resolved' or b.validity!='valid':raise ValueError('output must be local, valid and resolved')
 for check in checks:
  kind=check.get('kind');bid=check.get('binding')
  if kind not in ('action_completed','type','field_exists','equals','resolved'):raise ValueError('unknown check')
  if kind=='action_completed':
   p=runtime.agent_state.get('__skills__',{}).get('pending',{}).get(check.get('execution_id'))
   if check.get('receipt_key') is not None:
    receipt=runtime.receipts.get(check['receipt_key']);signature=receipt.get('signature',{}) if receipt else {};owner=signature.get('frame')
    result=receipt.get('result') if receipt else None
    if not receipt or 'result' not in receipt or (isinstance(result,dict) and result.get('status') in ('waiting','failed')) or owner not in runtime.frames or (owner!=frame and frame not in runtime.ancestors(owner)) or (check.get('action') is not None and signature.get('action')!=check['action']):raise ValueError('completed action receipt not found in task scope')
   elif not p or p.get('frame')!=frame or p.get('status')!='completed':raise ValueError('action not completed')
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
