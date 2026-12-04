"""Workplace bridge for the existing event scheduler and hybrid task planner.

The application remains responsible for polling external services and storing
snapshots. No asynchronous result is interpreted without task-local evidence.
"""
from copy import deepcopy
from datetime import datetime,timezone,timedelta
import json,uuid,threading
from functools import wraps
from runtime.unified import TaskRuntime,Action,ActionRegistry,StatefulAgent,LLMPlanner,HybridAgent
from runtime.unified.events import Event

def _serialized(method):
 @wraps(method)
 def call(self,*args,**kwargs):
  with self._mutex:return method(self,*args,**kwargs)
 return call

class WorkplaceEventAgent:
 def __init__(self,client,backend,*,timeout_seconds=120,observation_authorizations=None):
  if timeout_seconds is not None and (type(timeout_seconds) not in (int,float) or not 0<=timeout_seconds<=86400):raise ValueError('invalid timeout')
  if observation_authorizations is not None and not isinstance(observation_authorizations,dict):raise ValueError('authorization mapping required')
  self.client=client;self.backend=backend;self.timeout_seconds=timeout_seconds;self.observation_authorizations=deepcopy(observation_authorizations or {});self.active_frame=None;self._mutex=threading.RLock()
  self.runtime=TaskRuntime(ActionRegistry());self._register();self._attach()
 def _register(self):
  for spec in self.backend.list_capabilities():
   name=spec['name'];asynchronous=spec.get('asynchronous',False)
   if type(asynchronous) is not bool:raise ValueError('invalid asynchronous capability')
   inputs={k:'str' for k in spec['inputs']}
   def execute(_name=name,_async=asynchronous,**args):
    args=self.backend.validate(_name,args)
    if not self.active_frame:raise ValueError('no active frame for workplace action')
    if _async and any(p.get('frame')==self.active_frame and p.get('action')==_name and p.get('arguments')==args and p.get('timed_out') for p in self._state()['pending'].values()):raise ValueError('identical request already timed out; choose an alternative or clarification')
    if _async and {'room_id','sender'}<=set(args) and any(p.get('status')=='waiting' and p.get('arguments',{}).get('room_id')==args['room_id'] and p.get('arguments',{}).get('sender')==args['sender'] for p in self._state()['pending'].values()):raise ValueError('a reply from this sender and room is already pending; correlation would be ambiguous')
    eid='workplace_'+uuid.uuid4().hex
    self._state()['timeline'].append({'frame':self.active_frame,'event':'action_started','action':_name,'execution_id':eid,'time':datetime.now(timezone.utc).isoformat()})
    if self._state().get('resource_lease') is not None:raise RuntimeError('workplace resource already in use')
    self._state()['resource_lease']={'frame':self.active_frame,'execution_id':eid,'action':_name}
    try:result=self.backend.execute(_name,args,eid)
    except Exception as exc:
     self._state()['timeline'].append({'frame':self.active_frame,'event':'action_failed','action':_name,'execution_id':eid,'error':f'{type(exc).__name__}: {exc}','time':datetime.now(timezone.utc).isoformat()})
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
    if result.get('status')!='completed':raise ValueError('invalid workplace result')
    observation={'id':'observation:'+eid,'execution_id':eid,'source':'workplace','action':_name,'value':deepcopy(result.get('value'))}
    self.runtime.receive_observation(observation);self.runtime._event(self.active_frame,'observation_received',{'observation_id':observation['id']})
    self._state()['frame_queues'].setdefault(self.active_frame,[]).append({'event_id':observation['id'],'status':'delivered'})
    self._state()['timeline'].append({'frame':self.active_frame,'event':'action_completed','action':_name,'time':datetime.now(timezone.utc).isoformat()})
    return {'status':'completed','value':deepcopy(result.get('value')),'execution_id':eid}
   description=spec.get('description','')
   if asynchronous:description+=' This action waits for a future reply: supply intention_binding for an unresolved local binding. Its immediate result is a correlation record; the reply is a later observation.'
   classification=spec.get('execution_type','communication' if asynchronous else 'unknown')
   self.runtime.registry.register(Action(name,execute,inputs,'dict',kind='external',description=description,reply_event_type='tool_result' if asynchronous else None,reply_id_field='message_id',async_requires_intention=asynchronous,execution_type=classification))
 def _state(self):
  state=self.runtime.agent_state.setdefault('__workplace_events__',{'pending':{},'frame_queues':{},'timeline':[],'backend_state':None,'timeout_seconds':self.timeout_seconds})
  state.setdefault('frame_actions',{});state.setdefault('observation_authorizations',deepcopy(self.observation_authorizations));state.setdefault('published',{});state.setdefault('publication_failures',{});return state
 def _attach(self):
  self.app=StatefulAgent(lambda:LLMPlanner(self.client),runtime=self.runtime)
  self.app.manager.frame_hook=self._activate
  from runtime.unified.skills import SkillExecutor,SkillPlanner
  self.skill_runner=SkillExecutor(self.runtime,SkillPlanner(self.client),send_fn=self._skill_send,notify_fn=self._skill_notify)
  self._state()
 def _skill_send(self,frame,recipient,question,key):
  roots=[x for x in [frame]+self.runtime.ancestors(frame) if x in self.skill_runner.state['plans']]
  if len(roots)!=1:raise ValueError('skill root not found')
  contacts=self._state().get('skill_contacts',{}).get(roots[0],{})
  contact=contacts.get(recipient)
  if not isinstance(contact,dict):raise ValueError('recipient is not authorized for this skill')
  self._activate(frame)
  text=contact.get('question',question) if key.endswith(':request:1') else question
  args={'room_id':contact['room_id'],'sender':contact['sender'],'headers':contact['headers'],'text':text.replace('{recipient}',recipient)}
  result=self.runtime.execute_action(frame,'request_reply',args,idempotency_key=key)
  return {'message_id':result['message_id'],'reply_event_type':'tool_result'}
 def _skill_notify(self,frame,recipient,text,key):
  roots=[x for x in [frame]+self.runtime.ancestors(frame) if x in self.skill_runner.state['plans']]
  if len(roots)!=1:raise ValueError('skill root not found')
  contact=self._state().get('skill_contacts',{}).get(roots[0],{}).get(recipient)
  if not isinstance(contact,dict):raise ValueError('recipient is not authorized for this skill')
  headers=json.loads(contact['headers']);headers['Content-Type']='application/json'
  args={'url':'http://the-agent-company.com:3000/api/v1/chat.postMessage','method':'POST',
        'headers':json.dumps(headers),'body':json.dumps({'roomId':contact['room_id'],'text':text})}
  self._activate(frame);result=self.runtime.execute_action(frame,'service_request',args,idempotency_key=key)
  value=result.get('value') or {}
  try:body=json.loads(value.get('body',''))
  except (ValueError,TypeError):raise ValueError('invalid notification response')
  if value.get('status_code')!=200 or not body.get('success'):raise ValueError('notification rejected')
  return {'message_id':body.get('message',{}).get('_id'),'status':'sent'}
 @_serialized
 def submit_skill_plan(self,instruction,plan,contacts,task_id=None,budget=30,constraints=None):
  if type(budget) is not int or budget<0:raise ValueError('invalid skill inference budget')
  if not isinstance(contacts,dict) or not contacts:raise ValueError('authorized contacts required')
  if 'request_reply' not in self.runtime.registry.actions:raise ValueError('workplace reply capability unavailable')
  for name,contact in contacts.items():
   if not isinstance(name,str) or not name or not isinstance(contact,dict) or not {'room_id','sender','headers'}<=set(contact) or set(contact)-{'room_id','sender','headers','question'}:raise ValueError('invalid contact')
   if 'question' in contact and (not isinstance(contact['question'],str) or not contact['question']):raise ValueError('invalid entity question')
   self.backend.validate('request_reply',{'room_id':contact['room_id'],'sender':contact['sender'],'headers':contact['headers'],'text':'validation'})
  from runtime.unified.skills import SkillPlan
  checked=SkillPlan.model_validate(plan) if isinstance(plan,dict) else plan
  for step in checked.steps:
   recipients=step.inputs.get('recipients') if step.skill=='collect_information' else [step.inputs.get('recipient')] if step.skill in ('request_information','notify') else []
   if isinstance(recipients,list) and any(not (isinstance(name,dict) and set(name)=={'$output'}) and (not isinstance(name,str) or name not in contacts) for name in recipients):raise PermissionError('skill recipient is not authorized')
  root=self.skill_runner.install(instruction,checked,task_id,constraints=constraints)
  self._state().setdefault('skill_contacts',{})[root]=deepcopy(contacts)
  self.skill_runner.state.setdefault('budgets',{})[root]={'remaining':budget,'calls':0}
  return root
 def _activate(self,frame):
  self.active_frame=frame
  if hasattr(self.backend,'activate_frame'):self.backend.activate_frame(frame)
  for item in self._state()['frame_queues'].get(frame,[]):
   if item['status']=='delivered':item['status']='presented'
 @_serialized
 def submit_task(self,instruction,constraints=None,task_id=None,budget=30):
  root=self.app.submit_task(instruction,constraints,task_id,budget);self.runtime.agent_state[root]['require_event_subscription']=True;return root
 @_serialized
 def install_plan(self,instruction,plan,task_id='task',budget=30):
  root=self.runtime.create_task(instruction,task_id=task_id);planner=LLMPlanner(self.client);self.app.planners[root]=planner;self.app.manager.planners[root]=planner
  worker=HybridAgent(self.runtime,planner,root,budget=budget);worker.state['require_event_subscription']=True;worker.install_plan(plan);return root
 @_serialized
 def receive_result(self,execution_id,result):
  pending=self._state()['pending'].get(execution_id)
  if not pending:raise KeyError('unknown workplace execution')
  if not isinstance(result,dict) or result.get('status') not in ('completed','failed'):raise ValueError('terminal result required')
  if pending['status']!='waiting':
   if pending['status']=='cancelled':
    self.runtime.receive_observation({'id':'late:'+execution_id,'execution_id':execution_id,'result':deepcopy(result)})
    return False
   if pending.get('timed_out') and pending.get('result')!=result:
    self.runtime.receive_observation({'id':'late:'+execution_id,'execution_id':execution_id,'result':deepcopy(result)})
    return False
   if pending.get('result')!=result:raise ValueError('conflicting duplicate result')
   return False
  now=datetime.now(timezone.utc).isoformat();event=Event('result:'+execution_id,'tool_result',now,'workplace',{'execution_id':execution_id,'result':deepcopy(result)},correlation_id=execution_id,task_id=pending['frame'])
  self.app.manager.receive(event);pending.update(status='event_recorded',result=deepcopy(result),event_id=event.id)
  self._state()['timeline'].append({'frame':pending['frame'],'event':'result_recorded','execution_id':execution_id,'time':now})
  return True
 @_serialized
 def receive_event(self,event):return self.app.receive_event(event)
 @_serialized
 def publish_observation(self,frame_id,binding_id,authorization):
  from runtime.unified import InformationResolver
  return InformationResolver(self.runtime).publish_observed_binding(frame_id,binding_id,authorization)
 @_serialized
 def bind_existing_information(self,frame_id,requirement_id,data_ref,binding_id,authorization):
  from runtime.unified import InformationResolver
  return InformationResolver(self.runtime).bind_existing(frame_id,requirement_id,data_ref,binding_id,authorization)
 def _poll(self):
  for eid,p in list(self._state()['pending'].items()):
   if p['status']!='waiting':continue
   if self.runtime.frames[p['frame']].status in ('completed','cancelled'):
    p['status']='cancelled';continue
   if self._state().get('resource_lease') is not None:raise RuntimeError('workplace resource already in use')
   self._state()['resource_lease']={'frame':p['frame'],'execution_id':eid,'action':'poll:'+p['action']}
   self._state()['timeline'].append({'frame':p['frame'],'event':'poll_started','execution_id':eid,'action':p['action'],'time':datetime.now(timezone.utc).isoformat()})
   try:
    if hasattr(self.backend,'activate_frame'):self.backend.activate_frame(p['frame'])
    result=self.backend.poll_pending(eid,p)
   except Exception as exc:result={'status':'failed','error':f'{type(exc).__name__}: {exc}'}
   finally:self._state()['resource_lease']=None
   self._state()['timeline'].append({'frame':p['frame'],'event':'poll_completed','execution_id':eid,'status':result.get('status'),'time':datetime.now(timezone.utc).isoformat()})
   if result.get('status') in ('completed','failed'):self.receive_result(eid,result);continue
   if result.get('status')!='waiting':self.receive_result(eid,{'status':'failed','error':'invalid polling result'});continue
   if p.get('deadline') and datetime.now(timezone.utc)>=datetime.fromisoformat(p['deadline']):
    p['timed_out']=True
    self.receive_result(eid,{'status':'failed','error':'Request timed out; consider another source, clarification, or partial completion.'})
 def _route(self):
  self.app.manager.process_pending()
  for event_id,entry in self.app.manager.state['inbox'].items():
   if entry.get('status')!='delivered':continue
   for sid in entry.get('matches',[]):
    frame=self.app.manager.state['subscriptions'][sid]['frame_id'];queue=self._state()['frame_queues'].setdefault(frame,[])
    if not any(item['event_id']==event_id for item in queue):queue.append({'event_id':event_id,'status':'delivered'})
  for eid,p in self._state()['pending'].items():
   if p['status']!='event_recorded':continue
   entry=self.app.manager.state['inbox'][p['event_id']]
   if entry['status']=='delivered':
    matches=entry['matches'];sub=self.app.manager.state['subscriptions'][matches[0]]
    if sub['frame_id']!=p['frame']:raise ValueError('event routed to incorrect frame')
    p['status']='delivered'
    self._state()['timeline'].append({'frame':p['frame'],'event':'resumed','execution_id':eid,'time':datetime.now(timezone.utc).isoformat()})
 def _after_step(self,snapshot_path):
  from runtime.unified import InformationResolver
  state=self._state();authorizations=state['observation_authorizations']
  for key,receipt in list(self.runtime.receipts.items()):
   sig=receipt['signature'];name=sig['action'];bid=sig.get('output_binding');frame=sig['frame']
   if key in state['published'] or key in state['publication_failures'] or name not in authorizations or not bid:continue
   try:state['published'][key]=InformationResolver(self.runtime).publish_observed_binding(frame,bid,authorizations[name])
   except Exception as exc:state['publication_failures'][key]=f'{type(exc).__name__}: {exc}'
  if snapshot_path:self.save(snapshot_path)
 @_serialized
 def run_until_idle(self,max_steps=50,snapshot_path=None):
  self._poll();self._route()
  if snapshot_path:self.save(snapshot_path)
  skill=self.skill_runner.run_until_idle(now=datetime.now(timezone.utc).isoformat(),max_steps=max_steps)
  self.app.manager.on_step=lambda:self._after_step(snapshot_path)
  try:out=self.app.manager.run(max_steps)
  finally:self.app.manager.on_step=None
  self._route()
  if snapshot_path:self.save(snapshot_path)
  return {'scheduler':out,'skills':skill,'waiting':sum(f.status=='waiting' for f in self.runtime.frames.values()),'pending_actions':sum(p['status']=='waiting' for p in self._state()['pending'].values()),'tasks':{k:f.status for k,f in self.runtime.frames.items()}}
 @_serialized
 def inspect(self):return {'runtime':self.app.inspect(),'workplace':deepcopy(self._state())}
 @_serialized
 def save(self,path):
  self._state()['backend_state']=self.backend.snapshot_state() if hasattr(self.backend,'snapshot_state') else None
  self.runtime.save(path)
 @classmethod
 def restore(cls,path,client,backend):
  agent=cls(client,backend);agent.runtime=TaskRuntime.load(path,registry=agent.runtime.registry);agent.timeout_seconds=agent._state().get('timeout_seconds',120)
  if agent._state().get('backend_state') is not None:backend.restore_state(agent._state()['backend_state'])
  agent._attach();return agent
