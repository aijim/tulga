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
     from runtime.unified.redaction import redact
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
    if result.get('status')!='completed':raise ValueError('invalid workplace result')
    observation={'id':'observation:'+eid,'execution_id':eid,'source':'workplace','action':_name,'value':deepcopy(result.get('value'))}
    self.runtime.receive_observation(observation);self.runtime._event(self.active_frame,'observation_received',{'observation_id':observation['id']})
    self._state()['frame_queues'].setdefault(self.active_frame,[]).append({'event_id':observation['id'],'status':'delivered'})
    self._state()['timeline'].append({'frame':self.active_frame,'event':'action_completed','action':_name,'time':datetime.now(timezone.utc).isoformat()})
    return {'status':'completed','value':deepcopy(result.get('value')),'execution_id':eid}
   description=spec.get('description','')
   if asynchronous:description+=' This action waits for a future reply: supply intention_binding for an unresolved local binding. Its immediate result is a correlation record; the reply is a later observation.'
   classification=spec.get('execution_type','communication' if asynchronous else 'unknown')
   self.runtime.registry.register(Action(name,execute,inputs,'dict',kind='external',description=description,reply_event_type='tool_result' if asynchronous else None,reply_id_field='message_id',async_requires_intention=asynchronous,execution_type=classification,shared_output=spec.get('shared_output',False)))
  if 'calculate_exact' not in self.runtime.registry.actions:
   from runtime.data_processing.arithmetic import calculate_exact
   self.runtime.registry.register(Action('calculate_exact',calculate_exact,{'spec_json':'str'},'dict',kind='deterministic',execution_type='pure_computation',description='Exact decimal arithmetic. spec_json is {operation,values,places,rounding}; operation is sum, divide (division is accepted), mean, percentage, or round; values are decimal strings or integers; places is required 0..12; rounding is half_even or half_up. Returns a decimal string.'))
  if 'service_request' in self.runtime.registry.actions:
   self.runtime.registry.register(Action('discover_contacts',self._discover_contacts,{'names':'list'},'dict',kind='external',description='Find uniquely named workplace users and prepare direct-message contacts for later information requests.'))
   if 'request_reply' in self.runtime.registry.actions:
    self.runtime.registry.register(Action('request_information',self._request_information,{'recipient':'str','question':'str'},'dict',kind='external',description='Ask a previously discovered contact for information and await their reply.',reply_event_type='tool_result',async_requires_intention=True))
    self.runtime.registry.register(Action('notify_contact',self._notify_contact,{'recipient':'str','text':'str'},'dict',kind='external',description='Send a message to a previously discovered contact without awaiting a reply.'))
 def _state(self):
  state=self.runtime.agent_state.setdefault('__workplace_events__',{'pending':{},'frame_queues':{},'timeline':[],'backend_state':None,'timeout_seconds':self.timeout_seconds})
  state.setdefault('frame_actions',{});state.setdefault('observation_authorizations',deepcopy(self.observation_authorizations));state.setdefault('published',{});state.setdefault('publication_failures',{});return state
 def _attach(self):
  if hasattr(self.backend,'attach_runtime'):self.backend.attach_runtime(self.runtime)
  self.app=StatefulAgent(lambda:LLMPlanner(self.client),runtime=self.runtime)
  self.app.manager.frame_hook=self._activate
  from runtime.unified.skills import SkillExecutor,SkillPlanner
  self.skill_runner=SkillExecutor(self.runtime,SkillPlanner(self.client),send_fn=self._skill_send,notify_fn=self._skill_notify,native_fn=self._skill_native,replan_fn=self._skill_replan)
  self._state()
 def _skill_send(self,frame,recipient,question,key):
  roots=[x for x in [frame]+self.runtime.ancestors(frame) if x in self._state().get('skill_contacts',{})]
  if len(roots)!=1:raise ValueError('skill root not found')
  contacts=self._state().get('skill_contacts',{}).get(roots[0],{})
  contact=contacts.get(recipient)
  if not isinstance(contact,dict):raise ValueError('recipient is not authorized for this skill')
  self._activate(frame)
  text=contact.get('question',question) if key.endswith(':request:1') else question
  args={'room_id':contact['room_id'],'sender':contact['sender'],'headers':contact['headers'],'text':text.replace('{recipient}',recipient)}
  result=self.runtime.execute_action(frame,'request_reply',args,idempotency_key=key)
  return {'message_id':result['message_id'],'reply_event_type':'tool_result'}
 def _request_information(self,recipient,question):
  if not self.active_frame:raise ValueError('active frame required')
  return self._skill_send(self.active_frame,recipient,question,self.active_frame+':request:'+uuid.uuid4().hex)
 def _notify_contact(self,recipient,text):
  if not self.active_frame:raise ValueError('active frame required')
  return self._skill_notify(self.active_frame,recipient,text,self.active_frame+':notify:'+uuid.uuid4().hex)
 def _skill_notify(self,frame,recipient,text,key):
  roots=[x for x in [frame]+self.runtime.ancestors(frame) if x in self._state().get('skill_contacts',{})]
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
 def _skill_native(self,frame,name,arguments,key):
  action=self.runtime.registry.actions.get(name)
  if action is None or action.reply_event_type:raise ValueError('registered synchronous action required')
  self._activate(frame);return self.runtime.execute_action(frame,name,arguments,idempotency_key=key)
 def _skill_contracts(self):
  readiness=self.backend.capability_readiness() if hasattr(self.backend,'capability_readiness') else {}
  return [{'name':a.name,'inputs':a.inputs,'output_type':a.output_type,'description':a.description,'execution_type':a.execution_type,**({'availability':readiness.get('owncloud',{'status':'unknown'})} if a.name in ('list_documents','download_document','upload_document') else {})} for a in self.runtime.registry.actions.values() if not a.reply_event_type]
 def _project_skill_context(self,root,context):
  # Project large values only when descendant frames can inspect the exact
  # scoped binding; do not modify the underlying value or its provenance.
  if 'inspect_binding' in self.runtime.registry.actions:
   from runtime.artifacts.views import binding_view
   for index,item in enumerate(context['bindings']):
    binding=self.runtime.retrieve_binding(root,item['id'])
    if binding.visibility not in ('descendants','global'):continue
    if binding.value!=item.get('value'):continue
    if isinstance(binding.value,dict) and (binding.value.get('status')=='failed' or 'error' in binding.value):continue
    if len(json.dumps(item['value'],ensure_ascii=False,default=str).encode('utf-8'))<=32768:continue
    view=binding_view({'id':binding.id,'name':binding.name,'type':binding.data_type,'value':binding.value,'meaning':binding.meaning,'version':binding.version,'provenance':deepcopy(binding.provenance)},'preview')
    view['access']='Use inspect_binding with this binding ID for authorized bounded fields or search; $output references still resolve the complete value.'
    context['bindings'][index]=view
  return context
 def _skill_planning_context(self,root):
  context=self.runtime.build_context(root,'skill_plan_extension');context.pop('available_actions',None)
  self._project_skill_context(root,context)
  history=self.skill_runner.state.get('archived_steps',{}).get(root,[])
  context['prior_steps']=[{'id':s['id'],'output':s['output'],'skill':s['skill'],'status':self.runtime.frames[root+':'+s['id']].status if root+':'+s['id'] in self.runtime.frames else 'pending'} for s in history+self.skill_runner.state['plans'][root]['steps']]
  context['execution_outcomes']=deepcopy(self.skill_runner.state.get('outcomes',{}).get(root,[]))
  return context
 def _skill_replan(self,root,error):
  context=self._skill_planning_context(root)
  return self.skill_runner._trace(self.skill_runner.planner.plan,self.runtime.frames[root].goal,context,self._skill_contracts(),error)
 def _discover_contacts(self,names):
  from urllib.parse import urlencode
  frame=self.active_frame
  if not frame or not isinstance(names,list) or not names or len(names)>50 or any(not isinstance(n,str) or not n for n in names) or len(set(names))!=len(names):raise ValueError('unique contact names required')
  roots=[x for x in [frame]+self.runtime.ancestors(frame) if x in self._state().get('skill_sessions',{})]
  if len(roots)!=1:raise ValueError('skill root not found')
  root=roots[0];session=self._state().get('skill_sessions',{}).get(root)
  if not session:raise PermissionError('workplace session unavailable')
  allowed=session.get('allowed_people')
  if allowed is not None and not set(names)<=set(allowed):raise PermissionError('contact outside authorized scope')
  headers=json.loads(session['headers']);headers['Content-Type']='application/json'
  def request(path,method,body,key):
   args={'url':'http://the-agent-company.com:3000/api/v1/'+path,'method':method,'headers':json.dumps(headers),'body':json.dumps(body) if body is not None else ''}
   result=self.runtime.execute_action(frame,'service_request',args,idempotency_key=key);value=result.get('value') or {}
   try:payload=json.loads(value.get('body',''))
   except (ValueError,TypeError):raise ValueError('invalid workplace discovery response')
   if value.get('status_code')!=200 or payload.get('success') is False:raise ValueError('workplace contact discovery failed')
   return payload
  query=urlencode({'query':json.dumps({'name':{'$in':names}}),'fields':json.dumps({'_id':1,'name':1,'username':1,'active':1})})
  users=request('users.list?'+query,'GET',None,frame+':users')['users'];selected={}
  for name in names:
   found=[u for u in users if u.get('name')==name and u.get('active') is not False]
   if len(found)!=1:raise ValueError('contact name is missing or ambiguous')
   selected[name]=found[0]
  contacts={}
  for index,name in enumerate(names):
   user=selected[name];room=request('im.create','POST',{'username':user['username']},frame+':room:'+str(index))['room']
   contacts[name]={'room_id':room.get('rid') or room['_id'],'sender':user['_id'],'headers':session['headers']}
  self._state().setdefault('skill_contacts',{}).setdefault(root,{}).update(contacts)
  return {'contacts':names,'count':len(names)}
 @_serialized
 def submit_autonomous_task(self,instruction,session_headers,task_id=None,budget=30,constraints=None,allowed_people=None,completion_contract=None,initial_bindings=None):
  if type(budget) is not int or budget<1:raise ValueError('positive inference budget required')
  if not isinstance(session_headers,str) or not isinstance(json.loads(session_headers),dict):raise ValueError('authenticated session headers required')
  if allowed_people is not None and (not isinstance(allowed_people,list) or any(not isinstance(n,str) or not n for n in allowed_people)):raise ValueError('invalid contact authorization')
  if initial_bindings is not None:
   import re
   from runtime.artifacts.views import binding_view
   if not isinstance(initial_bindings,dict) or len(initial_bindings)>32 or any(not isinstance(k,str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,63}',k) for k in initial_bindings):raise ValueError('invalid initial bindings')
   encoded=json.dumps(initial_bindings,allow_nan=False)
   if len(encoded.encode('utf-8'))>5_000_000 or json.loads(encoded)!=initial_bindings:raise ValueError('initial bindings must be bounded, lossless JSON values')
   if self.runtime.store.artifact_store is None:raise ValueError('artifact store required for initial bindings')
   task_id=task_id or 'skill_'+uuid.uuid4().hex
   views=[binding_view({'id':task_id+':'+name,'name':name,'type':'json','value':value},'auto') for name,value in initial_bindings.items()]
  else:views=[]
  error=None;attempts=0
  for _ in range(min(2,budget)):
   attempts+=1
   try:
    plan=self.skill_runner._trace(self.skill_runner.planner.plan,instruction,{'constraints':constraints or [],**({'available_bindings':views} if views else {})},self._skill_contracts(),error)
    plan=self.skill_runner.validate_plan(plan)
    if any(s.output in (initial_bindings or {}) for s in plan.steps):raise ValueError('plan output conflicts with caller input')
    break
   except Exception as exc:
    from agent.inference_safeguards import InferenceLimitError
    if isinstance(exc,InferenceLimitError):raise
    from runtime.unified.redaction import redact
    error=redact(f'{type(exc).__name__}: {exc}');self.skill_runner.state['errors'].append({'phase':'planning','error':error})
  else:raise ValueError('autonomous skill planning failed: '+str(error))
  root=self.skill_runner.install(instruction,plan,task_id,constraints=constraints,completion_contract=completion_contract)
  for name,value in (initial_bindings or {}).items():
   bid=root+':'+name;self.runtime.create_binding(root,{'id':bid,'name':name,'data_type':'json','visibility':'descendants'});self.runtime.resolve_binding(root,bid,value,{'source':'caller input'})
  self.skill_runner.state.setdefault('budgets',{})[root]={'remaining':budget-attempts,'calls':attempts}
  self._state().setdefault('skill_contacts',{})[root]={}
  self._state().setdefault('skill_sessions',{})[root]={'headers':session_headers,'allowed_people':deepcopy(allowed_people)}
  self.skill_runner.state.setdefault('selection',{})[root]='model_generated'
  return root
 @_serialized
 def submit_reactive_task(self,instruction,session_headers,task_id=None,budget=30,constraints=None,allowed_people=None):
  if not isinstance(session_headers,str) or not isinstance(json.loads(session_headers),dict):raise ValueError('authenticated session headers required')
  if allowed_people is not None and (not isinstance(allowed_people,list) or any(not isinstance(n,str) or not n for n in allowed_people)):raise ValueError('invalid contact authorization')
  root=self.app.submit_task(instruction,constraints,task_id,budget);self.runtime.agent_state[root]['require_event_subscription']=True
  self._state().setdefault('skill_contacts',{})[root]={};self._state().setdefault('skill_sessions',{})[root]={'headers':session_headers,'allowed_people':deepcopy(allowed_people)}
  return root
 @_serialized
 def submit_skill_plan(self,instruction,plan,contacts,task_id=None,budget=30,constraints=None,completion_contract=None):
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
  root=self.skill_runner.install(instruction,checked,task_id,constraints=constraints,completion_contract=completion_contract)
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
 def _poll(self,deadline_at=None):
  for eid,p in list(self._state()['pending'].items()):
   if deadline_at and datetime.now(timezone.utc)>=datetime.fromisoformat(deadline_at.replace('Z','+00:00')):return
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
 def run_until_idle(self,max_steps=50,snapshot_path=None,deadline_at=None):
  if deadline_at is not None:
   due=datetime.fromisoformat(deadline_at.replace('Z','+00:00'))
   if due.tzinfo is None:raise ValueError('deadline must include timezone')
   self._state()['execution_deadline']=deadline_at
  deadline_at=self._state().get('execution_deadline')
  expired=lambda:bool(deadline_at and datetime.now(timezone.utc)>=datetime.fromisoformat(deadline_at.replace('Z','+00:00')))
  if not expired():self._poll(deadline_at);self._route()
  if snapshot_path:self.save(snapshot_path)
  skill=self.skill_runner.run_until_idle(now=datetime.now(timezone.utc).isoformat(),max_steps=max_steps,deadline_at=deadline_at)
  self.app.manager.on_step=lambda:self._after_step(snapshot_path)
  try:out=self.app.manager.run(max_steps,deadline_at=deadline_at)
  finally:self.app.manager.on_step=None
  if not expired():self._route()
  from runtime.unified.reactive import run as run_reactive
  flat=run_reactive(self,max(0,max_steps-skill.get('steps',0)-out.get('steps',0)),deadline_at,snapshot_path)
  if snapshot_path:self.save(snapshot_path)
  assessments=self.skill_runner.state.get('completion_assessments',{})
  return {'scheduler':out,'skills':skill,'reactive':flat,'waiting':sum(f.status=='waiting' for f in self.runtime.frames.values()),'pending_actions':sum(p['status']=='waiting' for p in self._state()['pending'].values()),'tasks':{k:f.status for k,f in self.runtime.frames.items()},'goal_satisfaction':{k:v.get('semantic','unverified') for k,v in assessments.items()},'deadline_reached':expired()}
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
