"""A3 experimental incremental hierarchical τ² agent."""
import json,uuid
from tau2.data_model.message import AssistantMessage,UserMessage,ToolMessage,MultiToolMessage,ToolCall
from tulga.adapters.tau2.skill_agent import SkillTauAgent,State
from tulga.runtime.unified.skills import SkillExecutor
from tulga.runtime.unified.composite import CompositeExecution

class HierarchicalTauAgent(SkillTauAgent):
 def __init__(self,tools,domain_policy,client):
  super().__init__(tools,domain_policy,client);self.lifecycle=[];self.skills=[]
 def get_init_state(self,message_history=None):
  state=super().get_init_state(message_history);return self.attach_runtime(state.runtime)
 def attach_runtime(self,runtime):
  state=State(runtime);memory=runtime.agent_state.setdefault('__a3__',{'active_frame':None,'interactions':[],'local_messages':{},'archived_messages':{},'frame_contracts':{}})
  state.a3_memory=memory;state.active_frame=memory['active_frame'];state.interactions=memory['interactions'];state.local_messages=memory['local_messages'];state.archived_messages=memory['archived_messages'];return state
 def _call(self,purpose,data):
  prompt=json.dumps(data,ensure_ascii=False,default=str);reply=self.client.complete(prompt);self.calls.append({'kind':purpose,'usage':{'prompt_tokens':reply.input_tokens,'completion_tokens':reply.output_tokens},'reasoning_tokens':((reply.raw or {}).get('usage',{}).get('output_tokens_details') or {}).get('reasoning_tokens'),'latency':reply.latency_seconds,'prompt':data,'output':reply.text,'cost':None})
  text=reply.text.strip()
  if text.startswith('```'):text=text.split('\n',1)[1].rsplit('```',1)[0]
  value=json.loads(text)
  if not isinstance(value,dict):raise ValueError('expected object')
  return value
 def _validators(self):
  validators={}
  for tool in self.tools:
   def validate(args,t=tool):
    if not isinstance(args,dict) or set(args)-set(t.params.model_fields):raise ValueError('invalid arguments')
    return t.params.model_validate(args,strict=True).model_dump(exclude_unset=True)
   validators[tool.name]=validate
  return validators
 def _open_frame(self,state):
  root=state.runtime.build_context('tau','task_decomposition');root['available_actions']=[]
  data={'instruction':'Choose one useful next subtask toward the user goal. Return JSON {"goal":"...","inputs":["visible binding ids"],"expected_outputs":["descriptions"],"completion_conditions":["conditions"]}. Decompose incrementally; do not invent facts.','policy':self.domain_policy,'root_goal':root['goal'],'bindings':root['bindings'],'user_interactions':state.interactions,'capability_names':[t.name for t in self.tools]}
  proposal=self._call('task_planning',data);goal=proposal.get('goal');inputs=proposal.get('inputs',[])
  if not isinstance(goal,str) or not goal.strip() or not isinstance(inputs,list) or any(not isinstance(x,str) for x in inputs):raise ValueError('invalid subtask')
  expected=proposal.get('expected_outputs',[]);conditions=proposal.get('completion_conditions',[])
  if not isinstance(expected,list) or not isinstance(conditions,list) or any(not isinstance(x,str) for x in expected+conditions):raise ValueError('invalid task contract')
  fid='frame_'+uuid.uuid4().hex;state.a3_memory.setdefault('frame_contracts',{})[fid]={'expected_outputs':expected,'completion_conditions':conditions};state.runtime.create_subtask('tau',goal,inputs=inputs,task_id=fid);state.local_messages[fid]=[];state.active_frame=fid;state.a3_memory['active_frame']=fid;self.lifecycle.append({'event':'created','frame':fid,'goal':goal,'inputs':inputs})
 def _complete(self,state):
  fid=state.active_frame;r=state.runtime
  bindings=[b for b in r.store.find_bindings(scope=fid) if b.resolution=='resolved' and b.validity=='valid']
  for b in bindings:r.store._bindings[b.id].visibility='descendants'
  outputs=[b.id for b in bindings];local=state.local_messages[fid];state.archived_messages[fid]=local;state.local_messages[fid]=[];r.complete_task(fid,outputs)
  self.lifecycle.append({'event':'completed','frame':fid,'outputs':outputs,'archived_messages':len(local),'archived_characters':len(json.dumps(local,ensure_ascii=False))});state.active_frame=None;state.a3_memory['active_frame']=None
 def generate_next_message(self,message,state):
  executor=SkillExecutor(state.runtime,self.planner);messages=message.tool_messages if isinstance(message,MultiToolMessage) else [message]
  for m in messages:
   item=m.model_dump(mode='json',exclude_none=True,exclude={'usage','cost','timestamp','raw_data'})
   if isinstance(m,ToolMessage):
    composite=CompositeExecution(state.runtime,self.planner,self._validators())
    matches=[(sid,s) for sid,s in composite.state.items() if s.get('pending')==m.id and s['status']=='waiting']
    if matches:
     sid,s=matches[0];composite.receive_result(sid,m.id,m.content,bool(m.error));outcome=composite.advance(sid)
     if outcome['kind']=='completed':composite.finish(sid,[s['steps'][-1]['output']]);self.skills.append({'id':sid,'status':'completed'})
     else:self.skills.append({'id':sid,'status':outcome['kind']})
    else:
     pending=executor.state.get('pending',{}).get(m.id)
     if pending and pending.get('frame')!=state.active_frame:
      raise ValueError('tool result belongs to a different task frame')
     executor.receive_delegated(m.id,m.content,bool(m.error))
    state.local_messages[state.active_frame].append(item)
   elif isinstance(m,UserMessage):
    state.interactions.append(item);state.runtime.receive_observation({'id':'user_'+str(len(state.interactions)),'content':m.content})
  try:
   # Completion and re-planning are bounded within each externally visible turn.
   for _ in range(3):
    if state.active_frame is None:self._open_frame(state)
    fid=state.active_frame;ctx=state.runtime.build_context(fid,'action_selection');visible=set(state.runtime.frames[fid].inputs)|{b.id for b in state.runtime.store.find_bindings(scope=fid)};ctx['bindings']=[b for b in ctx['bindings'] if b['id'] in visible];ctx['constraints']=[x for x in ctx['constraints'] if x!=self.domain_policy];ctx['available_actions']=[]
    local=[];binding_ids={b['id'] for b in ctx['bindings']}
    for item in state.local_messages[fid]:
     copy=dict(item)
     if copy.get('role')=='tool' and not copy.get('error') and str(copy.get('id'))+':result' in binding_ids:copy['content']='Result is stored in binding '+str(copy['id'])+':result'
     local.append(copy)
    data={'instruction':'Operate only on current subtask. Return JSON {"kind":"tool","name":"...","arguments":{...}}, {"kind":"respond","text":"..."}, {"kind":"complete"}, or {"kind":"retrieve_archive","frame":"id"}, or {"kind":"skill","name":"retrieve_and_count","tool":"...","arguments":{...},"path":[...]}. The skill retrieves a collection and counts it. Complete the subtask when its goal is met; ask user for confirmations where policy requires. Use exported bindings.','policy':self.domain_policy,'root_goal':state.runtime.frames['tau'].goal,'active_context':ctx,'task_contract':state.a3_memory.get('frame_contracts',{}).get(fid,{}),'native_actions':[t.openai_schema for t in self.tools],'user_interactions':state.interactions,'local_history':local,'archived_frames':[{'id':x,'goal':state.runtime.frames[x].goal} for x in state.archived_messages]}
    d=self._call('action_planning',data);kind=d.get('kind')
    if kind=='complete':self._complete(state);continue
    if kind=='retrieve_archive':
     frame=d.get('frame')
     if frame not in state.archived_messages:raise ValueError('unknown archive')
     archive=state.archived_messages[frame]
     if len(json.dumps(archive,ensure_ascii=False))>20000:raise ValueError('archive exceeds retrieval bound')
     state.local_messages[fid].append({'role':'archive','frame':frame,'messages':archive});self.lifecycle.append({'event':'archive_retrieved','frame':fid,'source':frame});continue
    if kind=='respond' and isinstance(d.get('text'),str):
     out=AssistantMessage.text(d['text']);state.interactions.append(out.model_dump(mode='json',exclude_none=True));return out,state
    if kind=='skill' and d.get('name')=='retrieve_and_count':
     path=d.get('path')
     if not isinstance(path,list):raise ValueError('skill path required')
     sid='skill_'+uuid.uuid4().hex;raw=sid+':raw';count=sid+':count';state.runtime.create_subtask(fid,'Retrieve and count',outputs=[count],task_id=sid)
     composite=CompositeExecution(state.runtime,self.planner,self._validators());composite.start(sid,sid,[{'kind':'external','name':d['tool'],'arguments':d['arguments'],'output':raw},{'kind':'expression','output':count,'expression':{'op':'count','args':[{'ref':{'binding':raw,'path':path}}]}}]);request=composite.advance(sid)['request'];self.skills.append({'id':sid,'status':'started'});out=AssistantMessage.text('',tool_calls=[ToolCall(id=request['id'],name=request['name'],arguments=request['arguments'],requestor='assistant')]);state.local_messages[fid].append(out.model_dump(mode='json',exclude_none=True));return out,state
    if kind=='tool':
     tool=next(t for t in self.tools if t.name==d['name'])
     def validate(args):
      if not isinstance(args,dict) or set(args)-set(tool.params.model_fields):raise ValueError('invalid arguments')
      return tool.params.model_validate(args,strict=True).model_dump(exclude_unset=True)
     request=executor.delegate(fid,tool.name,d['arguments'],validate);out=AssistantMessage.text('',tool_calls=[ToolCall(id=request['id'],name=request['name'],arguments=request['arguments'],requestor='assistant')]);state.local_messages[fid].append(out.model_dump(mode='json',exclude_none=True));return out,state
    raise ValueError('invalid action decision')
   raise ValueError('internal planning limit reached')
  except Exception as exc:self.errors.append(f'{type(exc).__name__}: {exc}');return AssistantMessage.text('I cannot complete the request with the available information.'),state
