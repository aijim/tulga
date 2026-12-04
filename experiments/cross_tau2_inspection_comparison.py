"""Frozen τ² view and inspection/query comparison across official dev tasks."""
import json,os
from runtime.artifacts.views import binding_view
from runtime.unified.redaction import redact
from adapters.tau2.inspectable_reactive import InspectableTauAgent
import experiments.cross_tau2_pilot as pilot

mode=os.environ.get('TULGA_INSPECTION_CONDITION','')
if mode not in ('full','bounded_none','bounded_inspect','bounded_query'):raise ValueError('set inspection condition')

class InspectionClient:
 def __init__(self,client):self.client=client;self.agent=None;self.prompts=[]
 def complete(self,prompt):
  p=json.loads(prompt);r=self.agent._controller.runtime;frame=self.agent._controller.active_frame
  for i,b in enumerate(p.get('bindings',[])):
   if b.get('name')!='Complete tool result; inspect when view is partial':continue
   try:value=r.retrieve_binding(frame,b['id']).value
   except (KeyError,PermissionError,ValueError):continue
   size=len(json.dumps(value,ensure_ascii=False).encode());base={'id':b['id'],'name':b['name'],'type':b['type'],'value':value}
   if mode=='full':p['bindings'][i]=binding_view(base,'full')
   elif size>2048:p['bindings'][i]=binding_view(base,'preview')
  if mode in ('bounded_inspect','bounded_query'):p['instruction']+=' Partial bindings are incomplete. Inspect their scoped binding IDs when their omitted information is needed.'
  self.prompts.append(redact(p));return self.client.complete(json.dumps(p,ensure_ascii=False,default=str))

class InspectionAgent(InspectableTauAgent):
 def __init__(self,tools,domain_policy,client,budget=30):self.view_client=InspectionClient(client);super().__init__(tools,domain_policy,self.view_client,budget)
 def get_init_state(self,message_history=None):
  state=super().get_init_state(message_history);self.view_client.agent=state.agent
  if mode=='bounded_none':state.agent._controller.runtime.registry.actions.pop('inspect_binding')
  elif mode=='bounded_inspect':
   inspector=state.backend.backends[1];original=inspector.validate
   def limited(name,args):
    checked=original(name,args)
    if checked['operation'] in ('filter','aggregate'):raise ValueError('query operations unavailable in this condition')
    return checked
   inspector.validate=limited
   state.agent._controller.runtime.registry.actions['inspect_binding'].description='Inspect scoped bindings using describe, schema, preview, field, rows, search, or full. options is a JSON object; field takes path and bounded offset/limit.'
  return state
 def generate_next_message(self,message,state):
  out,state=super().generate_next_message(message,state)
  for trace,actual in zip(self.calls,self.view_client.prompts):trace['actual_prompt']=actual
  return out,state

pilot.TulgaReactiveTauAgent=InspectionAgent
if __name__=='__main__':pilot.main()
