"""Frozen τ² development experiment: views and scoped reference selection."""
import json,os,sys
from runtime.artifacts.views import binding_view
from runtime.unified.redaction import redact
from adapters.tau2.reference_reactive import ReferenceTauAgent
import experiments.cross_tau2_pilot as pilot

mode=os.environ.get('TULGA_REFERENCE_CONDITION','')
if mode not in ('full_history','compact_optional','reference_contract'):raise ValueError('set a predeclared reference condition')

class ViewClient:
 def __init__(self,client):self.client=client;self.prompts=[]
 def complete(self,prompt):
  p=json.loads(prompt)
  if mode!='full_history':
   for i,b in enumerate(p.get('bindings',[])):
    if b.get('name')=='Complete tool result; inspect when view is partial' and 'value' in b:
     p['bindings'][i]=binding_view({k:v for k,v in b.items() if k not in ('view','complete','size_bytes')},'schema')
   for h in p.get('history',[]):
    e=h.get('event') if isinstance(h,dict) else None
    if isinstance(e,dict) and str(e.get('id','')).startswith('result:'):
     h['event']={'id':e['id'],'notice':'Tool result exists in a scoped binding; inspect it for details.','complete':False}
   marker='Public conversation so far: '
   if marker in p.get('goal',''):
    prefix,raw=p['goal'].split(marker,1)
    try:
     history=json.loads(raw)
     for message in history:
      if message.get('role')=='tool' and 'content' in message:message['content']='[Previous tool result omitted from this context; current-scope bindings may be inspected.]'
     p['goal']=prefix+marker+json.dumps(history,ensure_ascii=False)
    except (ValueError,TypeError):pass
  if mode=='reference_contract':p['instruction']+=' Prefer scoped $ref values when an action argument comes from an existing binding; use inspection when needed to locate exact fields. Do not guess.'
  self.prompts.append(redact(p));return self.client.complete(json.dumps(p,ensure_ascii=False,default=str))
 def complete_tools(self,prompt,tools):
  if mode!='full_history':raise ValueError('native tool calls require the full-history condition')
  self.prompts.append(redact(json.loads(prompt)))
  return self.client.complete_tools(prompt,tools)

class ExperimentAgent(ReferenceTauAgent):
 def __init__(self,tools,domain_policy,client,budget=30):
  self.view_client=ViewClient(client);self.seen_reference_events=0;super().__init__(tools,domain_policy,self.view_client,budget,mode=mode)
 def generate_next_message(self,message,state):
  out,state=super().generate_next_message(message,state)
  for trace,actual in zip(self.calls,self.view_client.prompts):trace['actual_prompt']=actual
  events=state.backend.delegate.reference_events[self.seen_reference_events:]
  if events and self.calls:self.calls[-1].setdefault('delegation_events',[]).extend(events)
  self.seen_reference_events+=len(events)
  return out,state

pilot.TulgaReactiveTauAgent=ExperimentAgent
if __name__=='__main__':
 pilot.main()
 # The pilot already writes immutable output. Add only aggregate reference
 # evidence from the official tool messages and actual decisions, not values.
