"""Require references for bound string values in a separate τ² condition."""
import os
os.environ['TULGA_REFERENCE_CONDITION']='reference_contract'
from adapters.tau2.required_reactive import RequiredTauAgent
from experiments.cross_tau2_binding_selection import ViewClient
import experiments.cross_tau2_pilot as pilot
class RequiredExperiment(RequiredTauAgent):
 def __init__(self,tools,domain_policy,client,budget=30):self.view_client=ViewClient(client);self.seen_events=0;super().__init__(tools,domain_policy,self.view_client,budget,mode='reference_contract')
 def generate_next_message(self,message,state):
  out,state=super().generate_next_message(message,state)
  for trace,prompt in zip(self.calls,self.view_client.prompts):trace['actual_prompt']=prompt
  events=state.backend.delegate.reference_events[self.seen_events:]
  if events and self.calls:self.calls[-1].setdefault('delegation_events',[]).extend(events)
  self.seen_events+=len(events);return out,state
pilot.TulgaReactiveTauAgent=RequiredExperiment
if __name__=='__main__':pilot.main()
