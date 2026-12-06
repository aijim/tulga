"""Experiment: require references for literal strings already present in local tool-result bindings."""
import json
from tulga.adapters.tau2.reference_reactive import ReferenceTauBackend,ReferenceTauAgent
from tulga.adapters.tau2.v01_reactive import State
from tulga.adapters.tau2.inspectable_reactive import ScopedInspector
from tulga.adapters.workplace.browser_backend import CombinedBackend
from tulga import TulgaAgent

class RequiredTauBackend(ReferenceTauBackend):
 def validate(self,name,args):
  checked=super().validate(name,args);raw=json.loads(args['arguments_json']);literals=[]
  def scan(x):
   if isinstance(x,dict):
    if set(x)=={'$ref'}:return
    for v in x.values():scan(v)
   elif isinstance(x,list):
    for v in x:scan(v)
   elif isinstance(x,str) and len(x)>=4:literals.append(x)
  scan(raw);known=set()
  def collect(x):
   if isinstance(x,dict):
    for v in x.values():collect(v)
   elif isinstance(x,list):
    for v in x:collect(v)
   elif isinstance(x,str) and len(x)>=4:known.add(x)
  for binding in self.runtime.find_bindings(self.frame):
   if binding.name=='Complete tool result; inspect when view is partial' and binding.resolution=='resolved' and binding.validity=='valid':collect(binding.value)
  if any(x in known for x in literals):raise ValueError('argument repeats a visible source value; use a scoped $ref to that value')
  return checked

class RequiredTauAgent(ReferenceTauAgent):
 def get_init_state(self,message_history=None):
  delegate=RequiredTauBackend(self.tools,'reference_contract');backend=CombinedBackend(delegate,ScopedInspector());backend.queue=delegate.queue;backend.tools=delegate.tools;backend.delegate=delegate
  agent=TulgaAgent(self.client,backend,timeout_seconds=None)
  for name in delegate.tools:
   action=agent._controller.runtime.registry.actions[name];action.description=action.description.split(' This action waits for a future reply:')[0];action.description+=' If an argument repeats a string from a current tool-result binding, it must be passed by a scoped reference.'
  history=[m.model_dump(mode='json',exclude_none=True,exclude={'usage','cost','timestamp','raw_data'}) for m in (message_history or [])]
  return State(agent,backend,history)
