"""Experiment: force bounded views for large original tool-result bindings."""
import json
from tulga.runtime.artifacts.views import binding_view
from tulga.runtime.unified.redaction import redact
from tulga.adapters.tau2.inspectable_reactive import InspectableTauAgent

class ForcedViewClient:
 def __init__(self,client,threshold=2048):self.client=client;self.threshold=threshold;self.prompts=[]
 def complete(self,prompt):
  data=json.loads(prompt)
  for i,binding in enumerate(data['bindings']):
   if binding.get('name')=='Complete tool result; inspect when view is partial' and binding.get('view')=='full' and binding.get('size_bytes',0)>self.threshold:
    b={k:v for k,v in binding.items() if k not in ('view','complete','size_bytes')}
    data['bindings'][i]=binding_view(b,'preview')
  data['instruction']+=' For partial tool-result bindings use inspect_binding to retrieve required omitted fields.'
  self.prompts.append(redact(data))
  return self.client.complete(json.dumps(data,ensure_ascii=False,default=str))

class ForcedViewTauAgent(InspectableTauAgent):
 def __init__(self,tools,domain_policy,client,budget=30):
  self.view_client=ForcedViewClient(client);super().__init__(tools,domain_policy,self.view_client,budget)
 def generate_next_message(self,message,state):
  out,state=super().generate_next_message(message,state)
  for trace,prompt in zip(self.calls,self.view_client.prompts):trace['actual_prompt']=prompt
  return out,state
