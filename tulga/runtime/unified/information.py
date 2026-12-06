"""Explicit shared immutable values and freshness-aware, opt-in acquisition reuse.

Authorization is an exact caller-supplied boundary, not an identity provider.
This in-process prototype does not coordinate across processes or machines.
"""
from copy import deepcopy
from dataclasses import asdict,dataclass,field
from datetime import datetime,timezone
import hashlib,json,math,threading,time,uuid,weakref
from tulga.agent.validator import validate_value

_LOCKS=weakref.WeakKeyDictionary()
_REQUEST_LOCKS=weakref.WeakKeyDictionary()
_LOCKS_LOCK=threading.Lock()

def _lock(runtime):
    with _LOCKS_LOCK:
        if runtime not in _LOCKS:_LOCKS[runtime]=threading.RLock()
        return _LOCKS[runtime]

def _request_lock(runtime,key):
    with _LOCKS_LOCK:
        requests=_REQUEST_LOCKS.setdefault(runtime,weakref.WeakValueDictionary())
        request_lock=requests.get(key)
        if request_lock is None:request_lock=threading.RLock();requests[key]=request_lock
        return request_lock

def _canonical(value):
    from tulga.runtime.unified.core import encode_json,decode_json
    options={'sort_keys':True,'ensure_ascii':False,'separators':(',',':'),'allow_nan':False}
    try:text=json.dumps(value,**options);restored=json.loads(text)
    except TypeError:
        text=json.dumps(value,**options,default=encode_json);restored=json.loads(text,object_hook=decode_json)
    if restored!=value:raise ValueError('information must be losslessly JSON serializable')
    return text

def _hash(value):return hashlib.sha256(_canonical(value).encode()).hexdigest()
def _now():return datetime.now(timezone.utc)
def _parse(value):
    t=datetime.fromisoformat(value.replace('Z','+00:00'))
    if t.tzinfo is None:raise ValueError('timezone required')
    return t.astimezone(timezone.utc)

def _authorization(auth):
    keys={'environment','tenant','account','principal','permissions','source'}
    if not isinstance(auth,dict) or set(auth)!=keys:raise ValueError('complete authorization boundary required')
    if any(not isinstance(auth[k],str) or not auth[k].strip() for k in keys-{'permissions'}):raise ValueError('non-empty authorization identifiers required')
    permissions=auth['permissions']
    if not isinstance(permissions,list) or not permissions or any(not isinstance(p,str) or not p.strip() for p in permissions):raise ValueError('explicit permissions required')
    return {**{k:auth[k] for k in keys-{'permissions'}},'permissions':sorted(set(permissions))}

@dataclass(frozen=True)
class FreshnessPolicy:
    mode:str
    max_age_seconds:float|None=None
    required_version:str|None=None
    snapshot_data_ref:str|None=None
    def __post_init__(self):
        if self.mode not in {'immutable','snapshot','max_age','revalidate','fresh'}:raise ValueError('invalid freshness policy')
        if self.mode=='max_age' and (type(self.max_age_seconds) not in (int,float) or not math.isfinite(self.max_age_seconds) or self.max_age_seconds<0):raise ValueError('max_age requires finite nonnegative seconds')
        if self.mode!='max_age' and self.max_age_seconds is not None:raise ValueError('max_age_seconds only applies to max_age')
        if self.mode=='immutable' and (not isinstance(self.required_version,str) or not self.required_version):raise ValueError('immutable policy requires an exact version')
        if self.mode!='immutable' and self.required_version is not None:raise ValueError('required_version only applies to immutable')
        if self.snapshot_data_ref is not None and (self.mode!='snapshot' or not isinstance(self.snapshot_data_ref,str) or not self.snapshot_data_ref):raise ValueError('snapshot reference requires snapshot mode')

@dataclass(frozen=True)
class InformationRequirement:
    id:str
    description:str
    data_type:str
    owner_task:str
    freshness_policy:FreshnessPolicy
    source_constraints:list[str]=field(default_factory=list)

@dataclass(frozen=True)
class DataObject:
    id:str
    data_type:str
    storage:str
    inline_value:object
    artifact_ref:str|None
    source:str
    acquired_at:str
    source_version:str|None
    provenance:list
    content_hash:str
    authorization_hash:str
    description:str=''

@dataclass(frozen=True)
class AcquisitionRecord:
    id:str
    action_name:str
    request_hash:str
    source:str
    acquired_at:str
    data_ref:str|None
    execution_id:str
    status:str
    authorization_hash:str
    implementation_version:str
    normalized_arguments:dict
    duration_seconds:float|None

class InformationResolver:
    def __init__(self,runtime,clock=None):
        self.runtime=runtime;self.clock=clock or _now
        self.state=runtime.agent_state.setdefault('__information__',{'requirements':{},'objects':{},'acquisitions':[],'decisions':[],'snapshots':{}})
    def workspace_authorization(self,authorization=None):
        """Return the host-controlled authorization boundary for this runtime."""
        with _lock(self.runtime):
            state=self.runtime.agent_state
            if '__information_workspace_auth__' not in state:
                ident=uuid.uuid4().hex
                state['__information_workspace_auth__']=_authorization(authorization or {'environment':'local','tenant':ident,'account':ident,'principal':ident,'permissions':['information.read'],'source':'workspace'})
            current=state['__information_workspace_auth__']
            if authorization is not None and _authorization(authorization)!=current:raise PermissionError('workspace authorization mismatch')
            return deepcopy(current)
    def create_requirement(self,requirement):
        if not isinstance(requirement,InformationRequirement) or not requirement.id or not requirement.description or not requirement.data_type:raise ValueError('invalid requirement')
        if requirement.owner_task not in self.runtime.frames or self.runtime.frames[requirement.owner_task].status!='active':raise ValueError('active requirement owner required')
        if not isinstance(requirement.freshness_policy,FreshnessPolicy) or not isinstance(requirement.source_constraints,list) or any(not isinstance(x,str) or not x for x in requirement.source_constraints):raise ValueError('invalid requirement specification')
        with _lock(self.runtime):
            if requirement.id in self.state['requirements']:raise ValueError('duplicate requirement')
            self.state['requirements'][requirement.id]=asdict(requirement)
        return requirement.id
    def _requirement(self,frame,requirement_id,auth):
        req=self.state['requirements'][requirement_id]
        if req['owner_task']!=frame:raise PermissionError('requirement belongs to another task')
        if req['source_constraints'] and auth['source'] not in req['source_constraints']:raise PermissionError('source not authorized by requirement')
        return req
    def _load_value(self,data_ref):
        obj=self.state['objects'][data_ref]
        if obj['storage']=='artifact':
            if self.runtime.store.artifact_store is None:raise ValueError('artifact store unavailable')
            value=self.runtime.store.artifact_store.get(obj['artifact_ref'])
        elif obj['storage']=='inline':value=deepcopy(obj['inline_value'])
        else:raise ValueError('invalid shared storage')
        if _hash(value)!=obj['content_hash']:raise ValueError('shared data integrity failure')
        return value
    def get_data(self,data_ref,authorization):
        auth=_authorization(authorization)
        with _lock(self.runtime):
            obj=self.state['objects'][data_ref]
            if obj['authorization_hash']!=_hash(auth):raise PermissionError('data authorization boundary mismatch')
            return self._load_value(data_ref)
    def register_derived(self,value,data_type,description,provenance,authorization,*,force_artifact=False):
        """Register one immutable derived observation; caller is trusted host code."""
        auth=_authorization(authorization);validate_value(data_type,value)
        if not isinstance(description,str) or not description or not isinstance(provenance,list):raise ValueError('description and provenance required')
        digest=_hash(value);store=self.runtime.store.artifact_store;ref=None;inline=deepcopy(value);storage='inline'
        if type(force_artifact) is not bool or (force_artifact and store is None):raise ValueError('artifact store required')
        # FileArtifactStore supports exact ordinary JSON, not tagged Decimal values.
        if store is not None and (force_artifact or len(_canonical(value).encode())>self.runtime.store.artifact_threshold):
            try:ref,_=store.put(value)
            except TypeError:
                if force_artifact:raise
            else:storage='artifact';inline=None
        did='data_'+uuid.uuid4().hex
        obj=asdict(DataObject(did,data_type,storage,inline,ref,auth['source'],_now().isoformat(),None,deepcopy(provenance),digest,_hash(auth),description))
        with _lock(self.runtime):self.state['objects'][did]=obj
        return did
    def bind_object(self,frame,data_ref,output_binding,authorization):
        """Bind a previously authorized immutable object without an acquisition requirement."""
        with _lock(self.runtime):
            self.runtime._active(frame);binding=self.runtime.retrieve_binding(frame,output_binding)
            if binding.scope!=frame or binding.resolution!='unresolved' or binding.validity!='valid':raise ValueError('output binding must be unresolved and local')
            value=self.get_data(data_ref,authorization);validate_value(binding.data_type,value)
            self.runtime.store.bind_shared(output_binding,data_ref,value,None,{'data_ref':data_ref})
            self.runtime._event(frame,'binding_resolved',{'binding':output_binding})
            return deepcopy(value)
    def rebind_object(self,frame,binding_id,data_ref,authorization,expected_version):
        """Explicitly move a local name to another immutable version."""
        with _lock(self.runtime):
            self.runtime._active(frame);binding=self.runtime.retrieve_binding(frame,binding_id)
            if (binding.scope!=frame or binding.storage!='shared' or binding.resolution!='resolved'
                or binding.validity!='valid' or type(expected_version) is not int or binding.version!=expected_version):
                raise ValueError('binding version or scope mismatch')
            # Authorization applies to both the currently bound and replacement object.
            self.get_data(binding.data_ref,authorization)
            value=self.get_data(data_ref,authorization);validate_value(binding.data_type,value)
            self.runtime.store.bind_shared(binding_id,data_ref,value,None,{'data_ref':data_ref,'rebound_from':binding.data_ref})
            self.runtime._event(frame,'binding_updated',{'binding':binding_id})
            return deepcopy(value)
    def publish_observed_binding(self,frame,binding_id,authorization):
        """Share an exact recorded read; never execute or cache an acquisition."""
        auth=_authorization(authorization)
        with _lock(self.runtime):
            self.runtime._active(frame);binding=self.runtime.retrieve_binding(frame,binding_id)
            if binding.scope!=frame or binding.resolution!='resolved' or binding.validity!='valid':raise ValueError('resolved local observation binding required')
            physical=self.runtime.store._bindings[binding_id]
            if physical.storage!='shared':raise ValueError('observation must reference an information object')
            previous=self.state['objects'][physical.data_ref]
            evidence=next((p for p in reversed(previous['provenance']) if isinstance(p,dict) and p.get('idempotency_key')),None)
            receipt=self.runtime.receipts.get(evidence['idempotency_key']) if evidence else None
            if not receipt or not receipt.get('completed_at'):raise ValueError('recorded acquisition receipt required')
            sig=receipt['signature'];action=self.runtime.registry.actions.get(sig['action'])
            receipt_value=self._load_value(receipt['result_ref']) if 'result_ref' in receipt else receipt['result']
            if sig['frame']!=frame or sig.get('output_binding')!=binding_id or receipt_value!=binding.value:raise ValueError('receipt does not match binding')
            if action is None or action.execution_type not in ('immutable_read','mutable_read') or action.effect is not None:raise ValueError('registered observation action required')
            value=deepcopy(binding.value);digest=_hash(value);version=action.source_version(deepcopy(value)) if action.source_version else None
            if version is not None and (not isinstance(version,str) or not version):raise ValueError('invalid source version')
            storage=previous['storage'];artifact_ref=previous['artifact_ref']
            if storage not in ('inline','artifact'):raise ValueError('unsupported observation storage')
            eid='acq_'+uuid.uuid4().hex;did='data_'+uuid.uuid4().hex;stamp=receipt['completed_at'];_parse(stamp)
            obj=asdict(DataObject(did,binding.data_type,storage,deepcopy(value) if storage=='inline' else None,artifact_ref,auth['source'],stamp,version,[eid],digest,_hash(auth),binding.meaning or binding.name))
            rec=asdict(AcquisitionRecord(eid,action.name,_hash({'observed_execution':evidence['idempotency_key']}),auth['source'],stamp,did,evidence['idempotency_key'],'completed',_hash(auth),action.implementation_version or 'unversioned',json.loads(_canonical(sig['arguments'])),None))
            self.state['objects'][did]=obj;self.state['acquisitions'].append(rec)
            self.runtime.store.bind_shared(binding_id,did,value,None,{'data_ref':did,'acquisition':[eid],'reuse':'published_observation'})
            receipt['result_ref']=did;receipt.pop('result',None)
            self.runtime._event(frame,'information_published',{'binding':binding_id,'data_ref':did})
            self.state['decisions'].append({'action':action.name,'data_ref':did,'outcome':'published_observation'})
            return did
    def bind_existing(self,frame,requirement_id,data_ref,output_binding,authorization):
        """Explicit memory retrieval; never performs or substitutes a world read."""
        auth=_authorization(authorization);req=self._requirement(frame,requirement_id,auth)
        policy=FreshnessPolicy(**req['freshness_policy'])
        if policy.mode in ('fresh','revalidate'):raise ValueError('requirement needs a world observation or source revalidation')
        with _lock(self.runtime):
            self.runtime._active(frame)
            if self.runtime.frames[frame].status!='active':raise ValueError('frame must be active')
            binding=self.runtime.retrieve_binding(frame,output_binding);obj=self.state['objects'][data_ref]
            if binding.scope!=frame or binding.resolution!='unresolved' or binding.validity!='valid':raise ValueError('output binding must be unresolved and local')
            if obj['authorization_hash']!=_hash(auth) or obj['source']!=auth['source']:raise PermissionError('data authorization boundary mismatch')
            if obj['data_type']!=req['data_type']:raise ValueError('data type does not match requirement')
            if policy.mode=='immutable' and obj['source_version']!=policy.required_version:raise ValueError('immutable version mismatch')
            if policy.mode=='snapshot' and policy.snapshot_data_ref!=data_ref:raise ValueError('explicit snapshot reference required')
            if policy.mode=='max_age':
                age=(self.clock()-_parse(obj['acquired_at'])).total_seconds()
                if not 0<=age<=policy.max_age_seconds:raise ValueError('data is outside the allowed age')
            value=self._load_value(data_ref);validate_value(req['data_type'],value);validate_value(binding.data_type,value)
            self.runtime.store.bind_shared(output_binding,data_ref,value,requirement_id,{'data_ref':data_ref,'acquisition':obj['provenance'],'reuse':'explicit_memory_retrieval'})
            self.runtime._event(frame,'binding_resolved',{'binding':output_binding})
            self.state['decisions'].append({'requirement':requirement_id,'data_ref':data_ref,'outcome':'explicit_memory_retrieval'})
            return deepcopy(value)
    def _key(self,action,args,auth):
        return _hash({'action':action.name,'arguments':args,'authorization':auth,'implementation_version':action.implementation_version,'execution_type':action.execution_type,'model_version':action.model_version,'prompt_version':action.prompt_version})
    def _select(self,frame,req,action,args,auth,now,*,perform_revalidation):
        key=self._key(action,args,auth);ah=_hash(auth);policy=FreshnessPolicy(**req['freshness_policy']);snapshot_key=_hash({'frame':frame,'requirement':req['id'],'request_hash':key})
        if policy.mode=='immutable' and action.execution_type!='immutable_read':raise ValueError('immutable policy requires an immutable read')
        records=[r for r in self.state['acquisitions'] if r['request_hash']==key and r['authorization_hash']==ah and r['status']=='completed' and r['data_ref'] in self.state['objects']]
        if policy.mode=='fresh':return None,'fresh',key,snapshot_key
        if policy.mode=='snapshot' and snapshot_key in self.state['snapshots']:
            ref=self.state['snapshots'][snapshot_key];obj=self.state['objects'].get(ref)
            if obj and obj['authorization_hash']==ah:return obj,'snapshot',key,snapshot_key
            raise ValueError('snapshot reference unavailable')
        if policy.mode=='snapshot' and not policy.snapshot_data_ref:
            return None,'snapshot_initial_acquisition',key,snapshot_key
        for record in reversed(records):
            obj=self.state['objects'][record['data_ref']]
            if obj['data_type']!=req['data_type'] or obj['source']!=auth['source']:continue
            if policy.mode=='immutable':
                if action.execution_type!='immutable_read':raise ValueError('immutable policy requires an immutable read')
                if obj['source_version']!=policy.required_version:continue
                return obj,'hit',key,snapshot_key
            if policy.mode=='snapshot':
                if obj['id']==policy.snapshot_data_ref:return obj,'snapshot',key,snapshot_key
                continue
            if policy.mode=='max_age':
                age=(now-_parse(obj['acquired_at'])).total_seconds()
                if 0<=age<=policy.max_age_seconds:return obj,'hit',key,snapshot_key
            if policy.mode=='revalidate':
                if not perform_revalidation:return None,'revalidation_required',key,snapshot_key
                if action.revalidate is None or not obj['source_version']:return None,'revalidation_unavailable',key,snapshot_key
                started=time.perf_counter()
                try:version=action.revalidate(**deepcopy(args))
                except Exception as exc:
                    self.state['decisions'].append({'requirement':req['id'],'outcome':'revalidation_failed','error':f'{type(exc).__name__}: {exc}','duration_seconds':time.perf_counter()-started})
                    return None,'revalidation_failed',key,snapshot_key
                self.state['decisions'].append({'requirement':req['id'],'outcome':'revalidation_check','data_ref':obj['id'],'matched':bool(isinstance(version,str) and version and version==obj['source_version']),'duration_seconds':time.perf_counter()-started})
                if isinstance(version,str) and version and version==obj['source_version']:return obj,'revalidated',key,snapshot_key
                return None,'version_changed',key,snapshot_key
        if policy.mode=='snapshot' and policy.snapshot_data_ref:raise ValueError('requested snapshot is unavailable or unauthorized')
        return None,'miss',key,snapshot_key
    def inventory(self,frame,requirement_id,action_name,arguments,authorization):
        auth=_authorization(authorization);req=self._requirement(frame,requirement_id,auth);action=self.runtime.registry.actions[action_name]
        if not action.cache_enabled:return {'requirement_id':requirement_id,'status':'not_cacheable'}
        args=self.runtime.check_preconditions(frame,action_name,arguments)
        with _lock(self.runtime):obj,status,_,_=self._select(frame,req,action,args,auth,self.clock(),perform_revalidation=False)
        result={'requirement_id':requirement_id,'description':req['description'],'data_type':req['data_type'],'source':auth['source'],'status':'available' if obj else status,'inspection':'retrieve binding after resolution'}
        if obj:result.update(data_ref=obj['id'],acquired_at=obj['acquired_at'],source_version=obj['source_version'],freshness=status)
        return result
    def resolve(self,frame,requirement_id,action_name,arguments,output_binding,authorization):
        auth=_authorization(authorization);req=self._requirement(frame,requirement_id,auth);action=self.runtime.registry.actions[action_name]
        if not action.cache_enabled:raise ValueError('action is not explicitly cacheable')
        if action.execution_type=='external_mutation' or action.effect is not None:raise ValueError('external effects cannot be cached')
        args=self.runtime.check_preconditions(frame,action_name,arguments)
        binding=self.runtime.retrieve_binding(frame,output_binding)
        if binding.scope!=frame or binding.resolution!='unresolved' or binding.validity!='valid':raise ValueError('output binding must be unresolved and local')
        key=self._key(action,args,auth)
        # Matching requests share a lock. Different acquisitions can run in
        # parallel; only state selection and commit hold the runtime lock.
        with _request_lock(self.runtime,key):
            now=self.clock()
            if not isinstance(now,datetime) or now.tzinfo is None:raise ValueError('clock must return timezone-aware datetime')
            with _lock(self.runtime):
                obj,status,key,snapshot_key=self._select(frame,req,action,args,auth,now,perform_revalidation=True)
            if obj is None:
                started=time.perf_counter()
                try:
                    value=action.function(**deepcopy(args));validate_value(action.output_type,value);validate_value(req['data_type'],value);validate_value(binding.data_type,value)
                    digest=_hash(value);source_version=action.source_version(deepcopy(value)) if action.source_version else None
                    if source_version is not None and (not isinstance(source_version,str) or not source_version):raise ValueError('invalid source version')
                    policy=FreshnessPolicy(**req['freshness_policy'])
                    if policy.mode=='immutable' and (action.execution_type!='immutable_read' or source_version!=policy.required_version):raise ValueError('immutable source version mismatch')
                    storage='inline';ref=None;inline=deepcopy(value)
                    if self.runtime.store.artifact_store is not None and len(_canonical(value).encode())>self.runtime.store.artifact_threshold:
                        ref,_=self.runtime.store.artifact_store.put(value);storage='artifact';inline=None
                except Exception as exc:
                    stamp=now.astimezone(timezone.utc).isoformat();eid='acq_'+uuid.uuid4().hex
                    failed=asdict(AcquisitionRecord(eid,action.name,key,auth['source'],stamp,None,'exec_'+uuid.uuid4().hex,'failed',_hash(auth),action.implementation_version,json.loads(_canonical(args)),time.perf_counter()-started))
                    failed['error']=f'{type(exc).__name__}: {exc}'
                    with _lock(self.runtime):self.state['acquisitions'].append(failed)
                    raise
                acquired_at=self.clock()
                if not isinstance(acquired_at,datetime) or acquired_at.tzinfo is None:raise ValueError('clock must return timezone-aware datetime')
                eid='acq_'+uuid.uuid4().hex;did='data_'+uuid.uuid4().hex;stamp=acquired_at.astimezone(timezone.utc).isoformat()
                obj=asdict(DataObject(did,req['data_type'],storage,inline,ref,auth['source'],stamp,source_version,[eid],digest,_hash(auth),req['description']))
                rec=asdict(AcquisitionRecord(eid,action.name,key,auth['source'],stamp,did,'exec_'+uuid.uuid4().hex,'completed',_hash(auth),action.implementation_version,json.loads(_canonical(args)),time.perf_counter()-started))
                outcome='acquired'
                with _lock(self.runtime):self.state['objects'][did]=obj;self.state['acquisitions'].append(rec)
            else:
                value=self._load_value(obj['id']);validate_value(req['data_type'],value);validate_value(binding.data_type,value);outcome=status
            with _lock(self.runtime):
                self.runtime._active(frame)
                current=self.runtime.retrieve_binding(frame,output_binding)
                if self.runtime.frames[frame].status!='active' or current.scope!=frame or current.resolution!='unresolved' or current.validity!='valid':raise ValueError('output binding is no longer available')
                if req['freshness_policy']['mode']=='snapshot':self.state['snapshots'][snapshot_key]=obj['id']
                self.runtime.store.bind_shared(output_binding,obj['id'],value,requirement_id,{'data_ref':obj['id'],'acquisition':obj['provenance'],'reuse':outcome})
                self.runtime._event(frame,'binding_resolved',{'binding':output_binding})
                self.state['decisions'].append({'requirement':requirement_id,'action':action_name,'data_ref':obj['id'],'outcome':outcome,'selection':status})
            return deepcopy(value)
