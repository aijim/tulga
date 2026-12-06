"""Optional scoped-reference bridge for the official ToolSandbox role loop."""
import ast,hashlib,json,re
from tulga.runtime.execution_binding.references import resolve_arguments
from tulga.runtime.unified.core import ScopedStore
from tulga.runtime.unified.redaction import redact
from tool_sandbox.common.execution_context import RoleType,get_current_context
from tool_sandbox.common.message_conversion import Message,openai_tool_call_to_python_code
from tulga.adapters.toolsandbox.role import DeferredSandboxBackend,TulgaSandboxRole
from types import SimpleNamespace
from tulga.adapters.workplace.inspection import BindingInspectionBackend

class ScopedInspector(BindingInspectionBackend):
 def attach_runtime(self,runtime):self.agent=SimpleNamespace(state=SimpleNamespace(runtime=runtime,active_frame=None))
 def activate_frame(self,frame):self.agent.state.active_frame=frame
from tulga.adapters.workplace.browser_backend import CombinedBackend
from tulga import TulgaAgent

class ReferenceBackend(DeferredSandboxBackend):
 def __init__(self,tools,mode):super().__init__(tools);self.mode=mode;self.runtime=None;self.frame=None;self.events=[]
 def attach_runtime(self,runtime):self.runtime=runtime
 def activate_frame(self,frame):self.frame=frame
 def list_capabilities(self):
  specs=super().list_capabilities()
  for spec in specs:spec['description']+=' Scoped references in arguments_json use {"$ref":{"binding":"binding-id","path":["field"]}}; the runtime resolves them before execution.'
  return specs
 def _hydrate(self,args):
  if not isinstance(args,dict) or set(args)!={'arguments_json'} or not isinstance(args['arguments_json'],str) or len(args['arguments_json'])>32000:raise ValueError('bounded arguments_json required')
  data=json.loads(args['arguments_json'],parse_constant=lambda _:(_ for _ in ()).throw(ValueError('non-finite number')))
  return resolve_arguments(ScopedStore(self.runtime,self.frame),data)
 def validate(self,name,args):
  hydrated=self._hydrate(args);super().validate(name,{'arguments_json':json.dumps(hydrated,ensure_ascii=False,allow_nan=False)});return dict(args)
 def execute(self,name,args,execution_id):
  self.validate(name,args);raw=json.loads(args['arguments_json']);refs=[]
  def visit(x):
   if isinstance(x,dict):
    if '$ref' in x:refs.append(x['$ref'])
    else:
     for y in x.values():visit(y)
   elif isinstance(x,list):
    for y in x:visit(y)
  visit(raw);hydrated=self._hydrate(args);self.queue.append({'name':name,'arguments':hydrated,'id':execution_id})
  encoded=json.dumps(hydrated,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode();self.events.append({'action':name,'id':execution_id,'references':refs,'reference_count':len(refs),'argument_sha256':hashlib.sha256(encoded).hexdigest()})
  return {'status':'waiting','continuation':{}}

class ViewClient:
 def __init__(self,client,mode):self.client=client;self.mode=mode;self.prompts=[]
 def complete(self,text):
  p=json.loads(text)
  if self.mode!='full_history':
   from tulga.runtime.artifacts.views import binding_view
   for i,b in enumerate(p.get('bindings',[])):
    if b.get('name')=='Complete tool result' and 'value' in b:p['bindings'][i]=binding_view({k:v for k,v in b.items() if k not in ('view','complete','size_bytes')},'schema')
   for h in p.get('history',[]):
    if isinstance(h,dict) and isinstance(h.get('event'),dict) and str(h['event'].get('id','')).startswith('result:'):h['event']={'id':h['event']['id'],'notice':'Scoped tool result is available as a binding.','complete':False}
  if self.mode=='reference_contract':p['instruction']+=' Prefer a scoped $ref for action arguments derived from a tool result; inspect as necessary and do not guess.'
  self.prompts.append(redact(p));return self.client.complete(json.dumps(p,ensure_ascii=False,default=str))

class ReferenceSandboxRole(TulgaSandboxRole):
 def __init__(self,client,budget=30,mode='reference_contract'):
  self.view_client=ViewClient(client,mode);super().__init__(self.view_client,budget);self.mode=mode;self._seen_events=0
 def respond(self,ending_index=None):
  messages=self.filter_messages(self.get_messages(ending_index=ending_index));self.messages_validation(messages);last=messages[-1]
  if last.sender==RoleType.SYSTEM:return
  if self.agent is None:
   delegate=ReferenceBackend(self.get_available_tools(),self.mode);self.backend=CombinedBackend(delegate,ScopedInspector());self.backend.queue=delegate.queue;self.backend.schemas=delegate.schemas;self.backend.delegate=delegate;self.agent=TulgaAgent(self.client,self.backend,timeout_seconds=None)
   self.history.extend({'role':'system','content':m.content} for m in messages if m.sender==RoleType.SYSTEM and m.recipient==RoleType.AGENT)
   for name in delegate.schemas:
    action=self.agent._controller.runtime.registry.actions[name];action.description=action.description.split(' This action waits for a future reply:')[0]
  if last.sender==RoleType.USER:
   self.history.append({'role':'user','content':last.content});self.turns+=1;self.active='sandbox_turn_'+str(self.turns);remaining=self.budget-len(self.calls)
   if remaining<=0:self.add_messages([Message(sender=RoleType.AGENT,recipient=RoleType.USER,content='Execution budget exhausted.')]);return
   history=self.history if self.mode=='full_history' else [{**m,'content':'[Previous tool result omitted]'} if m.get('role')=='tool' else m for m in self.history]
   self.agent.submit('Follow the user request without inventing tool results. Public conversation: '+json.dumps(history,ensure_ascii=False),execution_mode='reactive',task_id=self.active,budget=remaining)
  elif last.sender==RoleType.EXECUTION_ENVIRONMENT:
   if not last.tool_call_exception:
    try:value=json.loads(last.content)
    except (ValueError,TypeError):
     try:value=ast.literal_eval(last.content)
     except (ValueError,SyntaxError,TypeError):value=last.content
    try:
     encoded=json.dumps(value,ensure_ascii=False,allow_nan=False)
     if json.loads(encoded)!=value:value=last.content
    except (ValueError,TypeError):value=last.content
    r=self.agent._controller.runtime;bid=self.active+':tool_result_'+last.openai_tool_call_id;r.create_binding(self.active,{'id':bid,'name':'Complete tool result','data_type':'json'});r.resolve_binding(self.active,bid,value,{'source':'official_toolsandbox','execution_id':last.openai_tool_call_id})
   result={'status':'failed','error':last.content} if last.tool_call_exception else {'status':'completed','value':last.content}
   self.agent.observe(last.openai_tool_call_id,result);self.history.append({'role':'tool','content':last.content})
  else:raise ValueError('unsupported message source')
  prior=self.agent.inspect(self.active).get('model_calls',0)
  for _ in range(3):
   self.agent.advance(max_steps=1)
   if self.backend.queue or self.agent.inspect(self.active)['status']!='active':break
  flat=self.agent._controller.runtime.agent_state['__flat_reactive__'][self.active];self.calls.extend(flat['traces'][prior:])
  for trace,actual in zip(self.calls,self.view_client.prompts):trace['actual_prompt']=actual
  events=self.backend.delegate.events[self._seen_events:]
  if events and self.calls:self.calls[-1].setdefault('delegation_events',[]).extend(events)
  self._seen_events+=len(events)
  if self.backend.queue:
   item=self.backend.queue.pop(0);execution_name=get_current_context().get_execution_facing_tool_name(item['name']) or item['name']
   if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',execution_name):raise ValueError('invalid execution tool name')
   from openai.types.chat.chat_completion_message_tool_call import ChatCompletionMessageToolCall,Function
   call=ChatCompletionMessageToolCall(id=item['id'],type='function',function=Function(name=item['name'],arguments=json.dumps(item['arguments'])))
   code=openai_tool_call_to_python_code(call,set(self.backend.schemas),execution_facing_tool_name=execution_name)
   response=Message(sender=RoleType.AGENT,recipient=RoleType.EXECUTION_ENVIRONMENT,content=code,openai_tool_call_id=item['id'],openai_function_name=item['name'])
  elif self.agent.inspect(self.active)['status']=='completed':response=Message(sender=RoleType.AGENT,recipient=RoleType.USER,content=self.agent.outputs(self.active)[0]['value']);self.history.append({'role':'assistant','content':response.content})
  else:
   self.errors.extend(t.get('error') for t in flat['traces'][prior:] if t.get('error'))
   if self.agent.inspect(self.active)['status']=='active':self.agent._controller.runtime.block_task(self.active,'adapter recovery limit reached')
   response=Message(sender=RoleType.AGENT,recipient=RoleType.USER,content='Unable to proceed with the available information.')
  self.add_messages([response])
