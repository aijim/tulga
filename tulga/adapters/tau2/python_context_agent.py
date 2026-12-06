"""A1.1-P: descriptive Python context with unchanged JSON planner and executor."""
import json
from tulga.adapters.tau2.context_agent import ContextTauAgent
from tulga.runtime.python_interface.context_renderer import render_runtime_context

class RenderClient:
 def __init__(self,client):self.client=client;self.last_prompt=None
 def complete(self,prompt):
  data=json.loads(prompt);data['runtime_context']=render_runtime_context(data['runtime_context']);self.last_prompt=data
  return self.client.complete(json.dumps(data,ensure_ascii=False,default=str))
class PythonContextTauAgent(ContextTauAgent):
 def __init__(self,tools,domain_policy,client):
  self.renderer_client=RenderClient(client);super().__init__(tools,domain_policy,self.renderer_client)
 def generate_next_message(self,message,state):
  before=len(self.calls)
  try:return super().generate_next_message(message,state)
  finally:
   if len(self.calls)>before and self.renderer_client.last_prompt is not None:self.calls[-1]['prompt']=self.renderer_client.last_prompt
