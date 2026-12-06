"""Adapt host-provided capabilities to the existing action registry."""
from copy import deepcopy
from datetime import datetime, timezone, timedelta
import uuid
from tulga.runtime.unified.core import Action


def register_backend_actions(self):
  for spec in self.backend.list_capabilities():
   name=spec['name'];asynchronous=spec.get('asynchronous',False)
   if type(asynchronous) is not bool:raise ValueError('invalid asynchronous capability')
   inputs={k:'str' for k in spec['inputs']}
   def execute(_name=name,_async=asynchronous,**args):
    args=self.backend.validate(_name,args)
    if not self.active_frame:raise ValueError('no active frame for action')
    if _async and any(p.get('frame')==self.active_frame and p.get('action')==_name and p.get('arguments')==args and p.get('timed_out') for p in self._state()['pending'].values()):raise ValueError('identical request already timed out; choose an alternative or clarification')
    if _async:self._check_pending(_name,args)
    eid=self._execution_prefix+uuid.uuid4().hex
    self._state()['timeline'].append({'frame':self.active_frame,'event':'action_started','action':_name,'execution_id':eid,'time':datetime.now(timezone.utc).isoformat()})
    if self._state().get('resource_lease') is not None:raise RuntimeError('execution resource already in use')
    self._state()['resource_lease']={'frame':self.active_frame,'execution_id':eid,'action':_name}
    try:result=self.backend.execute(_name,args,eid)
    except Exception as exc:
     from tulga.runtime.unified.redaction import redact
     self._state()['timeline'].append({'frame':self.active_frame,'event':'action_failed','action':_name,'execution_id':eid,'error':redact(f'{type(exc).__name__}: {exc}'),'time':datetime.now(timezone.utc).isoformat()})
     raise
    finally:self._state()['resource_lease']=None
    if result.get('status')=='waiting':
     if not _async:raise ValueError('capability did not declare asynchronous execution')
     now=datetime.now(timezone.utc);deadline=(now+timedelta(seconds=self.timeout_seconds)).isoformat() if self.timeout_seconds is not None else None
     self._state()['pending'][eid]={'id':eid,'frame':self.active_frame,'action':_name,'arguments':deepcopy(args),'continuation':deepcopy(result.get('continuation',{})),'status':'waiting','created_at':now.isoformat(),'deadline':deadline}
     self._state()['frame_actions'].setdefault(self.active_frame,[]).append(eid)
     self._state()['timeline'].append({'frame':self.active_frame,'event':'waiting','execution_id':eid,'time':now.isoformat()})
     return {'message_id':eid,'status':'waiting'}
    if result.get('status')=='failed':raise RuntimeError(str(result.get('error','action failed')))
    if _async:raise ValueError('asynchronous capability did not return a waiting continuation')
    if result.get('status')!='completed':raise ValueError('invalid backend result')
    observation={'id':'observation:'+eid,'execution_id':eid,'source':self._state().get('event_source',self._event_source),'action':_name,'value':deepcopy(result.get('value'))}
    self.runtime.receive_observation(observation);self.runtime._event(self.active_frame,'observation_received',{'observation_id':observation['id']})
    self._state()['frame_queues'].setdefault(self.active_frame,[]).append({'event_id':observation['id'],'status':'delivered'})
    self._state()['timeline'].append({'frame':self.active_frame,'event':'action_completed','action':_name,'time':datetime.now(timezone.utc).isoformat()})
    return {'status':'completed','value':deepcopy(result.get('value')),'execution_id':eid}
   description=spec.get('description','')
   if asynchronous:description+=' This action waits for a future reply: supply intention_binding for an unresolved local binding. Its immediate result is a correlation record; the reply is a later observation.'
   classification=spec.get('execution_type','communication' if asynchronous else 'unknown')
   self.runtime.registry.register(Action(name,execute,inputs,'dict',kind='external',description=description,reply_event_type='tool_result' if asynchronous else None,reply_id_field='message_id',async_requires_intention=asynchronous,execution_type=classification,shared_output=spec.get('shared_output',False),shared_value_type=spec.get('shared_value_type')))
  if 'calculate_exact' not in self.runtime.registry.actions:
   from tulga.runtime.data_processing.arithmetic import calculate_exact
   self.runtime.registry.register(Action('calculate_exact',calculate_exact,{'spec_json':'str'},'dict',kind='deterministic',execution_type='pure_computation',description='Exact decimal arithmetic. spec_json is {operation,values,places,rounding}; operation is sum, divide (division is accepted), mean, percentage, or round; values are decimal strings or integers; places is required 0..12; rounding is half_even or half_up. Returns a decimal string.'))
