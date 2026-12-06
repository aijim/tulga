"""A1.1: remove exact duplicated prompt material without changing execution."""
import json
from tulga.adapters.tau2.skill_agent import SkillTauAgent

class ContextClient:
 def __init__(self,inner):self.inner=inner;self.last_prompt=None
 def complete(self,prompt):
  data=json.loads(prompt);ctx=data['runtime_context'];ctx['constraints']=[x for x in ctx['constraints'] if x!=data['policy']]
  ctx['available_actions']=[]
  bindings={b['id'] for b in ctx['bindings']}
  for message in data['visible_history']:
   if isinstance(message,dict) and message.get('role')=='tool' and not message.get('error'):
    bid=str(message.get('id'))+':result'
    if bid in bindings:message['content']='Tool result stored exactly in binding '+bid+'.'
  self.last_prompt=data
  return self.inner.complete(json.dumps(data,ensure_ascii=False,default=str))

class ContextTauAgent(SkillTauAgent):
 def __init__(self,tools,domain_policy,client):
  self.context_client=ContextClient(client);super().__init__(tools,domain_policy,self.context_client)
 def generate_next_message(self,message,state):
  before=len(self.calls)
  try:return super().generate_next_message(message,state)
  finally:
   if len(self.calls)>before and self.context_client.last_prompt is not None:self.calls[-1]['prompt']=self.context_client.last_prompt
