"""τ² experimental bridge: hydrate scoped references in JSON action arguments."""
import hashlib,json
from tulga.runtime.execution_binding.references import resolve_arguments
from tulga.runtime.unified.core import ScopedStore
from tulga.adapters.tau2.v01_reactive import DelegatedTauBackend,State
from tulga.adapters.tau2.inspectable_reactive import InspectableTauAgent,ScopedInspector
from tulga.adapters.workplace.browser_backend import CombinedBackend
from tulga import TulgaAgent

class ReferenceTauBackend(DelegatedTauBackend):
 def __init__(self,tools,mode):super().__init__(tools);self.mode=mode;self.runtime=None;self.frame=None;self.reference_events=[]
 def attach_runtime(self,runtime):self.runtime=runtime
 def activate_frame(self,frame):self.frame=frame
 def list_capabilities(self):
  items=super().list_capabilities()
  if self.mode=='reference_contract':
   for item in items:item['description']+=' arguments_json can use scoped runtime references in place of any JSON value: {"$ref":{"binding":"binding-id","path":["field"]}}. Runtime resolves and validates exact values before tool execution.'
  else:
   for item in items:item['description']+=' Optional scoped references inside arguments_json: {"$ref":{"binding":"binding-id","path":["field"]}}.'
  return items
 def _hydrate(self,args):
  if not isinstance(args,dict) or set(args)!={'arguments_json'} or not isinstance(args['arguments_json'],str) or len(args['arguments_json'])>32000:raise ValueError('arguments_json must be a bounded JSON string')
  obj=json.loads(args['arguments_json'],parse_constant=lambda _:(_ for _ in ()).throw(ValueError('non-finite number')))
  if not isinstance(obj,dict):raise ValueError('tool arguments must be an object')
  return resolve_arguments(ScopedStore(self.runtime,self.frame),obj)
 def validate(self,name,args):
  if name not in self.tools:raise ValueError('unknown or unauthorized action')
  hydrated=self._hydrate(args)
  super().validate(name,{'arguments_json':json.dumps(hydrated,ensure_ascii=False,allow_nan=False)})
  return dict(args)
 def execute(self,name,args,execution_id):
  obj=json.loads(args['arguments_json']);refs=[]
  def collect(value):
   if isinstance(value,dict):
    if '$ref' in value:refs.append(value['$ref'])
    else:
     for v in value.values():collect(v)
   elif isinstance(value,list):
    for v in value:collect(v)
  collect(obj)
  self.validate(name,args);expected=self._hydrate(args)
  resolved=super().validate(name,{'arguments_json':json.dumps(expected,ensure_ascii=False,allow_nan=False)})
  actual=json.loads(resolved['arguments_json']);self.queue.append({'id':execution_id,'name':name,'arguments':actual});canonical=lambda x:json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'))
  self.reference_events.append({'action':name,'references':refs,'reference_count':len(refs),'hydration_exact':actual==expected,'argument_sha256':hashlib.sha256(canonical(actual).encode()).hexdigest()})
  return {'status':'waiting','continuation':{}}

class ReferenceTauAgent(InspectableTauAgent):
 def __init__(self,tools,domain_policy,client,budget=30,mode='reference_contract'):
  self.mode=mode;super().__init__(tools,domain_policy,client,budget)
 def get_init_state(self,message_history=None):
  delegate=ReferenceTauBackend(self.tools,self.mode);backend=CombinedBackend(delegate,ScopedInspector());backend.queue=delegate.queue;backend.tools=delegate.tools;backend.delegate=delegate
  agent=TulgaAgent(self.client,backend,timeout_seconds=None)
  for name in delegate.tools:
   action=agent._controller.runtime.registry.actions[name];action.description=action.description.split(' This action waits for a future reply:')[0]
  history=[m.model_dump(mode='json',exclude_none=True,exclude={'usage','cost','timestamp','raw_data'}) for m in (message_history or [])]
  return State(agent,backend,history)
