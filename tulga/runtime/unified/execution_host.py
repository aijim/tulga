"""Generic capability, event and task coordination over the existing runtime.

The host supplies backend authorization and controls scheduling and persistence.
"""
from copy import deepcopy
from datetime import datetime, timezone, timedelta
import json, uuid, threading
from functools import wraps
from tulga.runtime.unified import TaskRuntime, Action, ActionRegistry, StatefulAgent, LLMPlanner, HybridAgent
from tulga.runtime.unified.events import Event

def _serialized(method):
 @wraps(method)
 def call(self,*args,**kwargs):
  with self._mutex:return method(self,*args,**kwargs)
 return call

class SnapshotConsistencyError(ValueError):
 """Restoration rejected persisted state with broken, known host relationships."""
 def __init__(self, diagnostics):
  self.diagnostics = diagnostics
  super().__init__('inconsistent execution snapshot: ' + '; '.join(diagnostics))


def _validate_restored_state(runtime, state_key):
 """Check only relationships explicitly recorded by the host; never infer effects."""
 state = runtime.agent_state.get(state_key, {})
 pending = state.get('pending', {})
 diagnostics = []
 for frame, execution_ids in state.get('frame_actions', {}).items():
  if frame not in runtime.frames:
   diagnostics.append(f'frame_actions references missing frame {frame!r}')
  for execution_id in execution_ids:
   entry = pending.get(execution_id)
   if entry is None:
    diagnostics.append(f'frame {frame!r} references missing pending execution {execution_id!r}')
   elif entry.get('frame') != frame:
    diagnostics.append(f'pending execution {execution_id!r} belongs to a different frame')
 for execution_id, entry in pending.items():
  if entry.get('frame') not in runtime.frames:
   diagnostics.append(f'pending execution {execution_id!r} references missing frame {entry.get("frame")!r}')
  if entry.get('status') == 'event_recorded':
   inbox = runtime.agent_state.get('__event_manager__', {}).get('inbox', {})
   if entry.get('event_id') not in inbox:
    diagnostics.append(f'pending execution {execution_id!r} references missing recorded event')
 if diagnostics:raise SnapshotConsistencyError(diagnostics)


class ExecutionHost:
 _event_source='backend'
 _execution_prefix='execution_'
 _state_key='__execution_host__'
 def __init__(self,client,backend,*,timeout_seconds=120,observation_authorizations=None):
  if timeout_seconds is not None and (type(timeout_seconds) not in (int,float) or not 0<=timeout_seconds<=86400):raise ValueError('invalid timeout')
  if observation_authorizations is not None and not isinstance(observation_authorizations,dict):raise ValueError('authorization mapping required')
  self.client=client;self.backend=backend;self.timeout_seconds=timeout_seconds;self.observation_authorizations=deepcopy(observation_authorizations or {});self.active_frame=None;self._mutex=threading.RLock()
  self.runtime=TaskRuntime(ActionRegistry());self._register();self._attach()
 def _register(self):
  from tulga.runtime.unified.backend_actions import register_backend_actions
  register_backend_actions(self)
 def _state(self):
  state=self.runtime.agent_state.setdefault(self._state_key,{'pending':{},'frame_queues':{},'timeline':[],'backend_state':None,'timeout_seconds':self.timeout_seconds})
  state.setdefault('frame_actions',{});state.setdefault('observation_authorizations',deepcopy(self.observation_authorizations));state.setdefault('published',{});state.setdefault('publication_failures',{});return state
 def _attach(self):
  if hasattr(self.backend,'attach_runtime'):self.backend.attach_runtime(self.runtime)
  self.app=StatefulAgent(lambda:LLMPlanner(self.client),runtime=self.runtime)
  self.app.manager.frame_hook=self._activate
  from tulga.runtime.unified.skills import SkillExecutor,SkillPlanner
  self.skill_runner=SkillExecutor(self.runtime,SkillPlanner(self.client,skills=self._skill_catalog()),native_fn=self._skill_native,replan_fn=self._skill_replan,**self._skill_hooks())
  self._state()
 def validate_task_context(self,context):pass
 def prepare_reactive_task(self,root,context):pass
 def _skill_catalog(self):
  from tulga.runtime.unified.skills import SKILLS
  return {name:skill for name,skill in SKILLS.items() if name!='generate_artifact'}
 def _skill_hooks(self):return {}
 def _check_pending(self,name,args):pass
 def _skill_native(self,frame,name,arguments,key):
  action=self.runtime.registry.actions.get(name)
  if action is None or action.reply_event_type:raise ValueError('registered synchronous action required')
  self._activate(frame);return self.runtime.execute_action(frame,name,arguments,idempotency_key=key)
 def _skill_contracts(self):
  return [{'name':a.name,'inputs':a.inputs,'output_type':a.shared_value_type or a.output_type,'description':a.description,'execution_type':a.execution_type} for a in self.runtime.registry.actions.values() if not a.reply_event_type]
 def _project_skill_context(self,root,context):
  # Project large values only when descendant frames can inspect the exact
  # scoped binding; do not modify the underlying value or its provenance.
  if 'inspect_binding' in self.runtime.registry.actions:
   from tulga.runtime.artifacts.views import binding_view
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
 @_serialized
 def submit_autonomous_task(self,instruction,task_id=None,budget=30,constraints=None,completion_contract=None,initial_bindings=None,application_context=None):
  if type(budget) is not int or budget<1:raise ValueError('positive inference budget required')
  if initial_bindings is not None:
   import re
   from tulga.runtime.artifacts.views import binding_view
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
    from tulga.agent.inference_safeguards import InferenceLimitError
    if isinstance(exc,InferenceLimitError):raise
    from tulga.runtime.unified.redaction import redact
    error=redact(f'{type(exc).__name__}: {exc}');self.skill_runner.state['errors'].append({'phase':'planning','error':error})
  else:raise ValueError('autonomous skill planning failed: '+str(error))
  root=self.skill_runner.install(instruction,plan,task_id,constraints=constraints,completion_contract=completion_contract)
  for name,value in (initial_bindings or {}).items():
   bid=root+':'+name;self.runtime.create_binding(root,{'id':bid,'name':name,'data_type':'json','visibility':'descendants'});self.runtime.resolve_binding(root,bid,value,{'source':'caller input'})
  self.skill_runner.state.setdefault('budgets',{})[root]={'remaining':budget-attempts,'calls':attempts}
  self.skill_runner.state.setdefault('selection',{})[root]='model_generated'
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
  if not pending:raise KeyError('unknown execution')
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
  now=datetime.now(timezone.utc).isoformat();event=Event('result:'+execution_id,'tool_result',now,self._state().get('event_source',self._event_source),{'execution_id':execution_id,'result':deepcopy(result)},correlation_id=execution_id,task_id=pending['frame'])
  self.app.manager.receive(event);pending.update(status='event_recorded',result=deepcopy(result),event_id=event.id)
  self._state()['timeline'].append({'frame':pending['frame'],'event':'result_recorded','execution_id':execution_id,'time':now})
  return True
 @_serialized
 def receive_event(self,event):return self.app.receive_event(event)
 @_serialized
 def publish_observation(self,frame_id,binding_id,authorization):
  from tulga.runtime.unified import InformationResolver
  return InformationResolver(self.runtime).publish_observed_binding(frame_id,binding_id,authorization)
 @_serialized
 def bind_existing_information(self,frame_id,requirement_id,data_ref,binding_id,authorization):
  from tulga.runtime.unified import InformationResolver
  return InformationResolver(self.runtime).bind_existing(frame_id,requirement_id,data_ref,binding_id,authorization)
 def _poll(self,deadline_at=None):
  for eid,p in list(self._state()['pending'].items()):
   if deadline_at and datetime.now(timezone.utc)>=datetime.fromisoformat(deadline_at.replace('Z','+00:00')):return
   if p['status']!='waiting':continue
   if self.runtime.frames[p['frame']].status in ('completed','cancelled'):
    p['status']='cancelled';continue
   if self._state().get('resource_lease') is not None:raise RuntimeError('execution resource already in use')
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
  from tulga.runtime.unified import InformationResolver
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
  from tulga.runtime.unified.reactive import run as run_reactive
  flat=run_reactive(self,max(0,max_steps-skill.get('steps',0)-out.get('steps',0)),deadline_at,snapshot_path)
  if snapshot_path:self.save(snapshot_path)
  assessments=self.skill_runner.state.get('completion_assessments',{})
  return {'scheduler':out,'skills':skill,'reactive':flat,'waiting':sum(f.status=='waiting' for f in self.runtime.frames.values()),'pending_actions':sum(p['status']=='waiting' for p in self._state()['pending'].values()),'tasks':{k:f.status for k,f in self.runtime.frames.items()},'goal_satisfaction':{k:v.get('semantic','unverified') for k,v in assessments.items()},'deadline_reached':expired()}
 @_serialized
 def inspect(self):return {'runtime':self.app.inspect(),'execution':deepcopy(self._state())}
 @_serialized
 def save(self,path):
  self._state()['backend_state']=self.backend.snapshot_state() if hasattr(self.backend,'snapshot_state') else None
  self.runtime.save(path)
 @classmethod
 def restore(cls,path,client,backend):
  agent=cls(client,backend);agent.runtime=TaskRuntime.load(path,registry=agent.runtime.registry)
  if agent._state_key=='__execution_host__' and '__workplace_events__' in agent.runtime.agent_state and '__execution_host__' not in agent.runtime.agent_state:
   agent.runtime.agent_state['__execution_host__']=agent.runtime.agent_state.pop('__workplace_events__')
   agent.runtime.agent_state['__execution_host__']['event_source']='workplace'
  _validate_restored_state(agent.runtime, agent._state_key)
  agent.timeout_seconds=agent._state().get('timeout_seconds',120)
  if agent._state().get('backend_state') is not None:backend.restore_state(agent._state()['backend_state'])
  agent._attach();return agent
