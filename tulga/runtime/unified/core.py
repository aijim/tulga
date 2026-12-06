"""Persistent scoped task execution using the project's existing binding primitives."""
from copy import deepcopy
from dataclasses import dataclass, field, asdict
import json, os, tempfile, uuid
from pathlib import Path
from decimal import Decimal
from typing import Callable
from tulga.runtime.binding_store import BindingStore
from tulga.runtime.binding import Binding
from tulga.runtime.execution_binding.references import resolve_reference
from tulga.runtime.execution_binding.expression import evaluate
from tulga.agent.validator import validate_value

class ActionExecutionError(RuntimeError):
    """A capability reports a verified failure before its declared effect."""
    def __init__(self, message, *, effect_status, error_code):
        if effect_status != 'failed_before_effect':
            raise ValueError('unsupported verified effect status')
        super().__init__(message)
        self.effect_status = effect_status
        self.error_code = error_code

@dataclass
class Frame:
    id: str
    goal: str
    parent: str | None = None
    constraints: list = field(default_factory=list)
    inputs: list = field(default_factory=list)
    outputs: list = field(default_factory=list)
    status: str = 'active'
    wait: dict | None = None
    history: list = field(default_factory=list)
    archived_history: list = field(default_factory=list)

@dataclass
class Action:
    name: str
    function: Callable
    inputs: dict = field(default_factory=dict)
    output_type: str = 'json'
    precondition: Callable = lambda args: True
    effect: Callable | None = None
    kind: str = 'deterministic'
    description: str = ''
    reply_event_type: str | None = None
    reply_id_field: str = 'message_id'
    execution_type: str = 'unknown'
    cache_enabled: bool = False
    implementation_version: str | None = None
    model_version: str | None = None
    prompt_version: str | None = None
    source_version: Callable | None = None
    revalidate: Callable | None = None
    async_requires_intention: bool = False
    shared_output: bool = False
    shared_value_type: str | None = None
    def __post_init__(self):
        if self.kind not in {'deterministic','external','llm'}: raise ValueError('invalid action kind')
        if self.execution_type not in {'unknown','pure_computation','immutable_read','mutable_read','external_mutation','communication','neural_inference'}:raise ValueError('invalid execution type')
        if type(self.cache_enabled) is not bool:raise ValueError('cache_enabled must be boolean')
        if self.cache_enabled and (self.execution_type not in {'pure_computation','immutable_read','mutable_read','neural_inference'} or not isinstance(self.implementation_version,str) or not self.implementation_version or self.effect is not None):raise ValueError('cacheable action requires safe semantics, implementation version, and no effect')
        if self.cache_enabled and self.execution_type=='neural_inference' and (not isinstance(self.model_version,str) or not self.model_version or not isinstance(self.prompt_version,str) or not self.prompt_version):raise ValueError('cacheable inference requires model and prompt versions')
        if type(self.async_requires_intention) is not bool or (self.async_requires_intention and not self.reply_event_type):raise ValueError('asynchronous intention contract requires a reply event')
        if type(self.shared_output) is not bool or (self.shared_output and self.reply_event_type):raise ValueError('shared output requires a synchronous action')
        if self.shared_value_type is not None and (not self.shared_output or not isinstance(self.shared_value_type,str) or not self.shared_value_type):raise ValueError('shared value type requires a shared output')

class ActionRegistry:
    def __init__(self): self.actions = {}
    def register(self, action):
        if action.name in self.actions: raise ValueError('duplicate action')
        self.actions[action.name] = action

class ScopedStore:
    def __init__(self, runtime, frame): self.runtime, self.frame = runtime, frame
    def get(self, binding_id): return self.runtime.retrieve_binding(self.frame, binding_id)

def validate_action_value(data_type,value):
    if isinstance(value,Decimal) and data_type.lower() in ('float','number'):return
    validate_value(data_type,value)

def encode_json(value):
    if isinstance(value,Decimal):return {'__runtime_decimal__':str(value)}
    raise TypeError('snapshot contains non-serializable value')

def decode_json(value):
    if set(value)=={'__runtime_decimal__'}:return Decimal(value['__runtime_decimal__'])
    return value

class TaskRuntime:
    def __init__(self, registry=None):
        self.registry = registry or ActionRegistry(); self.store = BindingStore(); self.frames = {}
        self.observations = {}; self.receipts = {}; self.beliefs = {}; self.events = []; self.agent_state = {}
        self.store.data_loader=self._load_shared_data
        self.store.data_provenance_loader=self._load_shared_provenance
    def _load_shared_data(self,data_ref):
        from tulga.runtime.unified.information import InformationResolver
        return InformationResolver(self)._load_value(data_ref)
    def _load_shared_provenance(self,data_ref):
        from tulga.runtime.unified.information import InformationResolver
        return deepcopy(InformationResolver(self).state['objects'][data_ref]['provenance'])
    def enable_artifacts(self,root,threshold=4096):
        from tulga.runtime.artifacts import FileArtifactStore
        if not isinstance(threshold,int) or threshold<0:raise ValueError('invalid artifact threshold')
        if self.store.artifact_store is not None:raise ValueError('artifact store already configured')
        self.store.artifact_store=FileArtifactStore(root);self.store.artifact_threshold=threshold
    def create_task(self, goal, constraints=None, task_id=None):
        return self.create_subtask(None, goal, constraints=constraints, task_id=task_id)
    def create_subtask(self, parent, goal, inputs=None, outputs=None, constraints=None, task_id=None):
        if parent is not None and (parent not in self.frames or self.frames[parent].status in ('completed','cancelled','blocked')): raise ValueError('invalid parent')
        fid = task_id or uuid.uuid4().hex
        if fid in self.frames or not goal: raise ValueError('duplicate task or empty goal')
        if parent:
            for bid in inputs or []:
                b=self.retrieve_binding(parent,bid)
                if b.visibility not in ('descendants','global'):raise ValueError('input is not visible to child')
        frame=Frame(fid,goal,parent,list(constraints or []),list(inputs or []),list(outputs or [])); self.frames[fid]=frame
        self._event(fid,'task_created',{'parent':parent}); return fid
    def ancestors(self,fid):
        result=[]; parent=self.frames[fid].parent
        while parent is not None: result.append(parent); parent=self.frames[parent].parent
        return result
    def _active(self,fid):
        if self.frames[fid].status in ('completed','cancelled','blocked'): raise ValueError('task is not active')
    def _event(self,fid,kind,data):
        event={'kind':kind,'frame':fid,'data':deepcopy(data)};self.events.append(event)
        if fid in self.frames:self.frames[fid].history.append(event)
    def create_binding(self,frame_id,specification):
        self._active(frame_id);spec=deepcopy(specification);spec['scope']=frame_id
        spec.setdefault('visibility','local');return self.store.create_binding(spec)
    def retrieve_binding(self,frame_id,binding_id):
        b=self.store._bindings[binding_id];ancestors=self.ancestors(frame_id)
        if b.scope != frame_id and not (b.visibility=='descendants' and b.scope in ancestors) and b.visibility!='global': raise PermissionError('binding not visible in task scope')
        return self.store.get_binding(binding_id)
    def resolve_binding(self,frame_id,binding_id,value,source):
        from tulga.runtime.unified.information import InformationResolver,_lock
        with _lock(self):
            self._active(frame_id);b=self.retrieve_binding(frame_id,binding_id)
            if b.scope != frame_id or b.resolution!='unresolved' or b.validity!='valid': raise ValueError('binding must be unresolved and local')
            validate_value(b.data_type,value)
            resolver=InformationResolver(self);auth=resolver.workspace_authorization()
            ref=resolver.register_derived(value,b.data_type,b.meaning or b.name,[deepcopy(source)],auth)
            resolver.bind_object(frame_id,ref,binding_id,auth)
            return self.retrieve_binding(frame_id,binding_id)
    def resolve_action_output(self,frame_id,binding_id,action_name,result,source):
        action=self.registry.actions[action_name]
        if not action.shared_output:return self.resolve_binding(frame_id,binding_id,result,source)
        from tulga.runtime.unified.information import InformationResolver
        descriptor=result.get('value') if isinstance(result,dict) else None
        if not isinstance(descriptor,dict) or not isinstance(descriptor.get('data_ref'),str):raise ValueError('shared action output requires an object reference')
        return InformationResolver(self).bind_object(frame_id,descriptor['data_ref'],binding_id,self.agent_state['__information_workspace_auth__'])
    def update_binding(self,frame_id,binding_id,value,source,expected_version=None):
        from tulga.runtime.unified.information import InformationResolver,_lock
        with _lock(self):
            self._active(frame_id);b=self.retrieve_binding(frame_id,binding_id)
            if b.scope != frame_id or b.resolution!='resolved' or b.validity!='valid' or (expected_version is not None and b.version!=expected_version): raise ValueError('binding update conflict or scope mismatch')
            validate_value(b.data_type,value)
            resolver=InformationResolver(self);auth=resolver.workspace_authorization()
            if b.storage!='shared':raise ValueError('binding must reference an information object')
            resolver.get_data(b.data_ref,auth)
            ref=resolver.register_derived(value,b.data_type,b.meaning or b.name,[deepcopy(source)],auth)
            resolver.rebind_object(frame_id,binding_id,ref,auth,b.version if expected_version is None else expected_version)
            return self.retrieve_binding(frame_id,binding_id)
    def invalidate_binding(self,frame_id,binding_id,reason):
        self._active(frame_id);b=self.retrieve_binding(frame_id,binding_id)
        if b.scope!=frame_id:raise PermissionError('cannot invalidate another scope')
        return self.store.invalidate_binding(binding_id,reason,status='invalid')
    def export_binding(self,frame_id,binding_id,target_scope,*,visibility=None):
        self._active(frame_id);b=self.retrieve_binding(frame_id,binding_id)
        if b.scope!=frame_id or target_scope!=self.frames[frame_id].parent or b.resolution!='resolved' or b.validity!='valid':raise ValueError('invalid export')
        return self.store.export_binding(binding_id,target_scope,visibility=visibility)
    def find_bindings(self,frame_id,requirement=''):
        result=[]
        for b in self.store.find_bindings(requirement):
            try:self.retrieve_binding(frame_id,b.id);result.append(b)
            except PermissionError:pass
        return result
    def suspend_task(self,task_id,condition):
        self._active(task_id)
        if not isinstance(condition,dict) or not condition:raise ValueError('wait condition required')
        f=self.frames[task_id];f.status='waiting';f.wait=deepcopy(condition);self._event(task_id,'suspended',{'condition':condition})
    def receive_observation(self,observation):
        o=deepcopy(observation);oid=o.get('id')
        if not isinstance(oid,str) or not oid:raise ValueError('observation id required')
        if oid in self.observations:
            if self.observations[oid]!=o:raise ValueError('observation id collision')
            return False
        self.observations[oid]=o;return True
    def retrieve_observation(self,observation_id):return deepcopy(self.observations[observation_id])
    def retrieve_archived_binding(self,frame_id,binding_id):
        b=self.store.archived(binding_id)
        if b.scope!=frame_id and self.frames[b.scope].parent!=frame_id:raise PermissionError('archived binding not visible')
        return b
    def retrieve_archived_history(self,frame_id,archived_frame_id):
        grants=self.agent_state.get('__related_history_grants__',[])
        if archived_frame_id!=frame_id and self.frames[archived_frame_id].parent!=frame_id and not any(g['recipient']==frame_id and g['source']==archived_frame_id for g in grants):raise PermissionError('archived frame not visible')
        return deepcopy(self.frames[archived_frame_id].archived_history)
    def grant_related_history(self,grantor,source_frame,recipient_frame):
        self._active(grantor)
        if self.frames[source_frame].status!='completed':raise ValueError('source history must be completed')
        if grantor not in self.ancestors(source_frame) or grantor not in self.ancestors(recipient_frame):raise PermissionError('grantor must own both task branches')
        if self.frames[recipient_frame].status in ('completed','cancelled'):raise ValueError('recipient must be active')
        grant={'grantor':grantor,'source':source_frame,'recipient':recipient_frame}
        grants=self.agent_state.setdefault('__related_history_grants__',[])
        if grant not in grants:grants.append(grant);self._event(grantor,'history_access_granted',grant)
    def interpret_observation(self,observation,frame_id,interpreter):
        # Interpretation is a proposal; it does not mutate runtime state.
        return interpreter(deepcopy(observation),self.build_context(frame_id,'interpret observation'))
    def apply_state_updates(self,frame_id,updates):
        # Validate all updates before applying any, so an invalid proposal has no partial effects.
        checked=[];seen=set()
        for u in updates:
            if set(u)-{'binding','value','source','expected_version'} or not {'binding','value','source'}<=set(u):raise ValueError('invalid update')
            bid=u['binding'];b=self.retrieve_binding(frame_id,bid)
            if bid in seen or b.scope!=frame_id or b.resolution!='resolved' or b.validity!='valid':raise ValueError('invalid update target')
            if 'expected_version' in u and u['expected_version']!=b.version:raise ValueError('binding version conflict')
            validate_value(b.data_type,u['value']);seen.add(bid);checked.append(u)
        return [self.update_binding(frame_id,u['binding'],u['value'],u['source'],u.get('expected_version')) for u in checked]
    def resume_task(self,task_id,observation):
        f=self.frames[task_id]
        if f.status!='waiting':raise ValueError('task is not waiting')
        if not all(observation.get(k)==v for k,v in f.wait.items()):raise ValueError('observation does not match wait condition')
        self.receive_observation(observation);f.status='active';f.wait=None;self._event(task_id,'resumed',{'observation_id':observation['id']})
    def notify_waiting_tasks(self,observation):
        self.receive_observation(observation);resumed=[]
        for f in self.frames.values():
            if f.status=='waiting' and all(observation.get(k)==v for k,v in f.wait.items()):self.resume_task(f.id,observation);resumed.append(f.id)
        return resumed
    def complete_task(self,task_id,outputs=None):
        self._active(task_id);f=self.frames[task_id]
        if f.status!='active':raise ValueError('waiting task cannot complete')
        if any(x.parent==task_id and x.status not in ('completed','cancelled') for x in self.frames.values()):raise ValueError('active children remain')
        ids=list(f.outputs if outputs is None else outputs)
        if f.outputs and set(ids)!=set(f.outputs):raise ValueError('output contract mismatch')
        for bid in ids:
            b=self.retrieve_binding(task_id,bid)
            if b.scope!=task_id or b.resolution!='resolved' or b.validity!='valid':raise ValueError('invalid output')
        if f.parent:
            for bid in ids:self.export_binding(task_id,bid,f.parent)
        self._event(task_id,'completed',{'outputs':ids});f.outputs=ids;f.archived_history.extend(f.history);f.history=[];f.status='completed';f.wait=None
        for b in self.store.find_bindings(scope=task_id):
            if b.id not in ids:self.store.archive_binding(b.id)
    def cancel_task(self,task_id,reason):
        self._active(task_id)
        for child in list(self.frames.values()):
            if child.parent==task_id and child.status not in ('completed','cancelled'):self.cancel_task(child.id,reason)
        f=self.frames[task_id];self._event(task_id,'cancelled',{'reason':reason});f.archived_history.extend(f.history);f.history=[];f.status='cancelled';f.wait=None
        for b in self.store.find_bindings(scope=task_id):self.store.archive_binding(b.id)
    def block_task(self,task_id,reason):
        self._active(task_id)
        if any(x.parent==task_id and x.status not in ('completed','cancelled','blocked') for x in self.frames.values()):raise ValueError('active children remain')
        self._event(task_id,'blocked',{'reason':reason});self.frames[task_id].status='blocked';self.frames[task_id].wait=None
    def _resolve(self,frame_id,value):
        if isinstance(value,dict):
            if set(value)=={'$ref'}:return resolve_reference(ScopedStore(self,frame_id),value['$ref'])
            if set(value)=={'$expr'}:return evaluate(value['$expr'],ScopedStore(self,frame_id))
            return {k:self._resolve(frame_id,v) for k,v in value.items()}
        if isinstance(value,list):return [self._resolve(frame_id,v) for v in value]
        return deepcopy(value)
    def evaluate_expression(self,frame_id,expression):return evaluate(expression,ScopedStore(self,frame_id))
    def check_preconditions(self,frame_id,action_name,arguments):
        self._active(frame_id)
        if self.frames[frame_id].status!='active':raise ValueError('waiting task cannot execute actions')
        action=self.registry.actions[action_name];args=self._resolve(frame_id,arguments)
        if set(args)!=set(action.inputs):raise ValueError('action input contract mismatch')
        for name,typ in action.inputs.items():validate_action_value(typ,args[name])
        if not action.precondition(args):raise ValueError('action precondition failed')
        return args
    def execute_action(self,frame_id,action_name,arguments,output_binding=None,idempotency_key=None,*,information_requirement=None,authorization=None):
        args=self.check_preconditions(frame_id,action_name,arguments);action=self.registry.actions[action_name]
        if information_requirement is not None and not action.cache_enabled:raise ValueError('shared information resolution requires an explicitly cacheable action')
        signature={'frame':frame_id,'action':action_name,'arguments':args,'output_binding':output_binding}
        if information_requirement is not None and action.cache_enabled:
            from tulga.runtime.unified.information import _authorization,_hash
            signature.update(information_requirement=information_requirement,authorization_hash=_hash(_authorization(authorization)))
        if idempotency_key and idempotency_key in self.receipts:
            receipt=self.receipts[idempotency_key]
            if receipt['signature']!=signature:raise ValueError('idempotency key collision')
            return self._load_shared_data(receipt['result_ref']) if 'result_ref' in receipt else deepcopy(receipt['result'])
        if output_binding:
            b=self.retrieve_binding(frame_id,output_binding)
            if b.scope!=frame_id or b.resolution!='unresolved' or b.validity!='valid':raise ValueError('output binding must be unresolved and local')
            groups={'str':'string','string':'string','int':'number','integer':'number','float':'number','number':'number','bool':'boolean','boolean':'boolean','dict':'object','object':'object','list':'list'}
            binding_type=groups.get(b.data_type.lower(),b.data_type.lower());result_type=action.shared_value_type or action.output_type;action_type=groups.get(result_type.lower(),result_type.lower())
            if binding_type.startswith('list['):binding_type='list'
            if action_type.startswith('list['):action_type='list'
            if binding_type not in ('any','json') and action_type not in ('any','json') and binding_type!=action_type:raise ValueError('action output type incompatible with binding')
        if information_requirement is not None and action.cache_enabled:
            if not output_binding or authorization is None:raise ValueError('shared acquisition requires an output binding and authorization')
            from tulga.runtime.unified.information import InformationResolver
            result=InformationResolver(self).resolve(frame_id,information_requirement,action_name,arguments,output_binding,authorization)
            if idempotency_key:self.receipts[idempotency_key]={'signature':deepcopy(signature),'result_ref':self.store._bindings[output_binding].data_ref}
            self._event(frame_id,'action_executed',{'action':action_name,'idempotency_key':idempotency_key,'shared_information':True})
            return deepcopy(result)
        result=action.function(**args);validate_action_value(action.output_type,result)
        if output_binding:self.resolve_action_output(frame_id,output_binding,action_name,result,{'action':action_name,'idempotency_key':idempotency_key})
        if action.effect:action.effect(self,frame_id,args,result)
        if idempotency_key:
            from datetime import datetime,timezone
            receipt={'signature':deepcopy(signature),'completed_at':datetime.now(timezone.utc).isoformat()}
            if output_binding and not action.shared_output:receipt['result_ref']=self.store._bindings[output_binding].data_ref
            else:receipt['result']=deepcopy(result)
            self.receipts[idempotency_key]=receipt
        self._event(frame_id,'action_executed',{'action':action_name,'idempotency_key':idempotency_key});return deepcopy(result)
    def build_context(self,frame_id,inference_purpose='',belief_keys=None,information_access=None):
        f=self.frames[frame_id];self._active(frame_id)
        constraints=[]
        for fid in list(reversed(self.ancestors(frame_id)))+[frame_id]:constraints.extend(self.frames[fid].constraints)
        bindings=[{'id':b.id,'name':b.name,'type':b.data_type,'value':deepcopy(b.value),'meaning':b.meaning,**({'data_ref':b.data_ref} if b.data_ref else {})} for b in self.find_bindings(frame_id) if b.resolution=='resolved' and b.validity=='valid']
        result={'goal':f.goal,'purpose':inference_purpose,'constraints':constraints,'active_task':{'id':f.id,'status':f.status,'inputs':f.inputs,'outputs':f.outputs},'bindings':bindings,'beliefs':{k:deepcopy(self.beliefs[k]) for k in (belief_keys or []) if k in self.beliefs},'active_history':deepcopy(f.history),'available_actions':[{'name':a.name,'inputs':a.inputs,'output_type':a.shared_value_type or a.output_type,'kind':a.kind,'description':a.description} for a in self.registry.actions.values()]}
        if information_access is not None:
            from tulga.runtime.unified.information import InformationResolver
            if not isinstance(information_access,list) or len(information_access)>50:raise ValueError('bounded information access list required')
            resolver=InformationResolver(self)
            result['available_information']=[resolver.inventory(frame_id,x['requirement_id'],x['action'],x['arguments'],x['authorization']) for x in information_access]
        return result
    def snapshot(self):
        from tulga.runtime.unified.information import _lock
        with _lock(self):
            state=dict(self.agent_state)
            if '__information__' in state:state['__information__']=deepcopy(state['__information__'])
            return {'version':1,'artifact_config':({'root':str(self.store.artifact_store.root),'threshold':self.store.artifact_threshold} if self.store.artifact_store else None),'frames':{k:asdict(v) for k,v in self.frames.items()},'bindings':[asdict(b) for b in self.store._bindings.values()],'archived_bindings':[asdict(b) for b in self.store._archived.values()],'observations':self.observations,'receipts':self.receipts,'beliefs':self.beliefs,'events':self.events,'agent_state':state}
    def save(self,path):
        path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.runtime-',suffix='.tmp')
        try:
            with os.fdopen(fd,'w',encoding='utf8') as f:json.dump(self.snapshot(),f,ensure_ascii=False,indent=2,default=encode_json);f.flush();os.fsync(f.fileno())
            os.replace(tmp,path)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)
    @classmethod
    def load(cls,path,registry=None):
        data=json.loads(Path(path).read_text(),object_hook=decode_json);
        if data.get('version')!=1:raise ValueError('unsupported snapshot version')
        r=cls(registry);config=data.get('artifact_config')
        if config:r.enable_artifacts(config['root'],config['threshold'])
        r.frames={k:Frame(**v) for k,v in data['frames'].items()};r.store._bindings={b['id']:Binding(**b) for b in data['bindings']};r.store._archived={b['id']:Binding(**b) for b in data['archived_bindings']}
        r.observations=data['observations'];r.receipts=data['receipts'];r.beliefs=data['beliefs'];r.events=data['events'];r.agent_state=data.get('agent_state',{});return r

class WorkflowController:
    """Run registered deterministic steps; planners may propose steps but cannot mutate state directly."""
    def __init__(self,runtime):self.runtime=runtime
    def execute_plan(self,frame_id,steps):
        results=[]
        for step in steps:
            if self.runtime.frames[frame_id].status!='active':break
            kind=step.get('kind')
            if kind=='action':results.append(self.runtime.execute_action(frame_id,step['name'],step['arguments'],step.get('output_binding'),step.get('idempotency_key')))
            elif kind=='wait':self.runtime.suspend_task(frame_id,step['condition']);break
            elif kind=='complete':self.runtime.complete_task(frame_id,step.get('outputs'));break
            else:raise ValueError('unsupported plan step')
        return results
    def plan_with(self,frame_id,planner,purpose='plan'):
        return planner(self.runtime.build_context(frame_id,purpose))
