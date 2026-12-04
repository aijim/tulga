"""TULGA v0.1 reactive role for the official ToolSandbox execution loop.

Run in an isolated environment compatible with ToolSandbox. Only host-generated
function-call statements are sent to its execution environment; arbitrary model
Python is not accepted. The benchmark remains authoritative for state/evaluation.
"""
import json
import re
from jsonschema import Draft202012Validator
from tool_sandbox.common.execution_context import RoleType,get_current_context
from tool_sandbox.common.message_conversion import Message,openai_tool_call_to_python_code
from tool_sandbox.common.tool_conversion import convert_to_openai_tools
from tool_sandbox.roles.base_role import BaseRole
from tulga import TulgaAgent

class DeferredSandboxBackend:
 def __init__(self,tools):
  self.schemas={}
  for item in convert_to_openai_tools(tools):
   function=item['function'];name=function['name'];schema=function['parameters']
   if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',name):raise ValueError('invalid tool name')
   Draft202012Validator.check_schema(schema);self.schemas[name]={'schema':schema,'description':function.get('description','')}
  self.queue=[]
 def list_capabilities(self):
  return [{'name':name,'description':doc['description']+' Supply arguments_json matching: '+json.dumps(doc['schema'],ensure_ascii=False),'inputs':{'arguments_json':'str'},'asynchronous':True,'execution_type':'unknown'} for name,doc in self.schemas.items()]
 def validate(self,name,args):
  if name not in self.schemas or not isinstance(args,dict) or set(args)!={'arguments_json'} or not isinstance(args['arguments_json'],str) or len(args['arguments_json'])>32000:raise ValueError('invalid or unavailable tool')
  parsed=json.loads(args['arguments_json'],parse_constant=lambda _:(_ for _ in ()).throw(ValueError('non-finite number')))
  if not isinstance(parsed,dict):raise ValueError('arguments must be a JSON object')
  Draft202012Validator(self.schemas[name]['schema']).validate(parsed);return dict(args)
 def execute(self,name,args,execution_id):
  self.validate(name,args);self.queue.append({'name':name,'arguments':json.loads(args['arguments_json']),'id':execution_id});return {'status':'waiting','continuation':{}}
 def poll_pending(self,execution_id,pending):return {'status':'waiting'}

class TulgaSandboxRole(BaseRole):
 role_type=RoleType.AGENT
 def __init__(self,client,budget=30):self.client=client;self.budget=budget;self.agent=None;self.backend=None;self.history=[];self.turns=0;self.calls=[];self.errors=[];self.active=None
 def respond(self,ending_index=None):
  messages=self.filter_messages(self.get_messages(ending_index=ending_index));self.messages_validation(messages)
  last=messages[-1]
  if last.sender==RoleType.SYSTEM:return
  if self.agent is None:
   self.backend=DeferredSandboxBackend(self.get_available_tools());self.agent=TulgaAgent(self.client,self.backend,timeout_seconds=None)
   self.history.extend({'role':'system','content':m.content} for m in messages if m.sender==RoleType.SYSTEM and m.recipient==RoleType.AGENT)
   for name in self.backend.schemas:
    action=self.agent._controller.runtime.registry.actions[name]
    action.description=action.description.split(' This action waits for a future reply:')[0]
  if last.sender==RoleType.USER:
   self.history.append({'role':'user','content':last.content});self.turns+=1;self.active='sandbox_turn_'+str(self.turns);remaining=self.budget-len(self.calls)
   if remaining<=0:self.add_messages([Message(sender=RoleType.AGENT,recipient=RoleType.USER,content='Execution budget exhausted.')]);return
   self.agent.submit('Follow the user request without inventing tool results. Public conversation: '+json.dumps(self.history,ensure_ascii=False),execution_mode='reactive',task_id=self.active,budget=remaining)
  elif last.sender==RoleType.EXECUTION_ENVIRONMENT:
   result={'status':'failed','error':last.content} if last.tool_call_exception else {'status':'completed','value':last.content}
   self.agent.observe(last.openai_tool_call_id,result);self.history.append({'role':'tool','content':last.content})
  else:raise ValueError('unsupported message source')
  prior=self.agent.inspect(self.active).get('model_calls',0)
  for _ in range(3):
   self.agent.advance(max_steps=1)
   if self.backend.queue or self.agent.inspect(self.active)['status']!='active':break
  flat=self.agent._controller.runtime.agent_state['__flat_reactive__'][self.active];self.calls.extend(flat['traces'][prior:])
  if self.backend.queue:
   item=self.backend.queue.pop(0);execution_name=get_current_context().get_execution_facing_tool_name(item['name']) or item['name']
   if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',execution_name):raise ValueError('invalid execution tool name')
   from openai.types.chat.chat_completion_message_tool_call import ChatCompletionMessageToolCall,Function
   tool_call=ChatCompletionMessageToolCall(id=item['id'],type='function',function=Function(name=item['name'],arguments=json.dumps(item['arguments'])))
   code=openai_tool_call_to_python_code(tool_call,set(self.backend.schemas),execution_facing_tool_name=execution_name)
   response=Message(sender=RoleType.AGENT,recipient=RoleType.EXECUTION_ENVIRONMENT,content=code,openai_tool_call_id=item['id'],openai_function_name=item['name'])
  elif self.agent.inspect(self.active)['status']=='completed':response=Message(sender=RoleType.AGENT,recipient=RoleType.USER,content=self.agent.outputs(self.active)[0]['value']);self.history.append({'role':'assistant','content':response.content})
  else:
   self.errors.extend(t.get('error') for t in flat['traces'][prior:] if t.get('error'))
   if self.agent.inspect(self.active)['status']=='active':self.agent._controller.runtime.block_task(self.active,'adapter recovery limit reached')
   response=Message(sender=RoleType.AGENT,recipient=RoleType.USER,content='Unable to proceed with the available information.')
  self.add_messages([response])
