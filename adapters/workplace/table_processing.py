"""Scoped artifact-backed table operations over the existing workplace boundary."""
import json
import re
from copy import deepcopy
from runtime.data_processing.table import MAX_BYTES, transform


class TableProcessingBackend:
    def __init__(self, runtime=None, authorization=None):
        self.runtime = runtime
        self.active_frame = None
        self.authorization = deepcopy(authorization)

    def attach_runtime(self, runtime):
        self.runtime = runtime

    def activate_frame(self, frame_id):
        self.active_frame = frame_id

    def _authorization(self):
        from runtime.unified.information import InformationResolver
        return InformationResolver(self.runtime).workspace_authorization(self.authorization)

    def list_capabilities(self):
        return [{'name':'process_table', 'execution_type':'pure_computation', 'shared_output':True,
                 'description':('Transform an authorized artifact-backed table binding. spec_json is a JSON object: operation plus missing (reject or drop); select uses columns; filter uses filters [{column,operator,value}] with eq/ne/lt/le/gt/ge; sort uses sort [{column,ascending}]; group_aggregate uses group_by and aggregates [{column,function,as}] with sum/count/min/max; join uses join {keys,how,cardinality} (inner/left; one_to_one/one_to_many/many_to_one). Tables have schema and rows, with decimal values as strings. Join requires right_binding, otherwise use an empty string. Output is an artifact reference and metadata, not a full table.'),
                 'inputs':{'binding':'str','right_binding':'str','spec_json':'str'}}]

    def validate(self, name, args):
        if name != 'process_table' or not isinstance(args,dict) or set(args) != {'binding','right_binding','spec_json'} or any(not isinstance(x,str) for x in args.values()):
            raise ValueError('invalid table processing arguments')
        if not args['binding'] or len(args['spec_json']) > 32000: raise ValueError('binding and bounded specification required')
        spec=json.loads(args['spec_json'])
        if not isinstance(spec,dict) or spec.get('operation') not in ('select','filter','sort','group_aggregate','join'): raise ValueError('unsupported table operation')
        if (spec['operation']=='join') != bool(args['right_binding']):raise ValueError('join requires exactly one right binding')
        return dict(args)

    def _input(self, binding_id):
        r=self.runtime; frame=self.active_frame
        physical=r.store._bindings.get(binding_id)
        if physical is None: raise ValueError('active table binding required')
        store=r.store.artifact_store
        if store is None: raise ValueError('artifact store required')
        ref=physical.artifact_ref if physical.storage=='artifact' else None
        if physical.storage=='shared':
            obj=r.agent_state.get('__information__',{}).get('objects',{}).get(physical.data_ref,{})
            if obj.get('storage')=='artifact':ref=obj.get('artifact_ref')
            if any(isinstance(x,dict) and x.get('action')=='process_table' for x in obj.get('provenance',[])):
                from runtime.unified.information import InformationResolver
                InformationResolver(r).get_data(physical.data_ref,self._authorization())
        if ref:
            if not re.fullmatch(r'sha256:[0-9a-f]{64}',ref):raise ValueError('invalid artifact reference')
            if (store.root/(ref[7:]+'.json')).stat().st_size>MAX_BYTES:raise ValueError('input artifact exceeds size limit')
        b=r.retrieve_binding(frame,binding_id)
        if b.resolution!='resolved' or b.validity!='valid':raise ValueError('binding unavailable')
        if ref and isinstance(b.value,dict) and set(b.value)=={'schema','rows'}:
            return b.value, ref
        if isinstance(b.value,dict) and 'artifact_ref' in b.value:raise PermissionError('artifact descriptors are not authorized bindings')
        raise ValueError('binding must contain an artifact-backed table')

    def execute(self,name,args,execution_id):
        args=self.validate(name,args)
        if self.runtime is None or self.active_frame is None:raise ValueError('attached runtime and active frame required')
        left,left_ref=self._input(args['binding']);right=None;refs=[left_ref]
        if args['right_binding']:
            right,right_ref=self._input(args['right_binding']);refs.append(right_ref)
        spec=json.loads(args['spec_json']);output,meta=transform(left,spec,right)
        ref,size=self.runtime.store.artifact_store.put(output)
        record={'action':'process_table','execution_id':execution_id,'frame':self.active_frame,'input_refs':refs,'input_bindings':[args['binding']]+([args['right_binding']] if args['right_binding'] else []),'specification':deepcopy(spec),'output_ref':ref}
        from runtime.unified.information import InformationResolver
        data_ref=InformationResolver(self.runtime).register_derived(output,'dict','Derived table', [record],self._authorization())
        record['data_ref']=data_ref
        return {'status':'completed','value':{'data_ref':data_ref,'artifact_ref':ref,'schema':output['schema'],'size_bytes':size,**meta,'provenance':record}}

    def poll(self,execution_id):raise KeyError('table operation completes synchronously')
