"""Scoped artifact-backed table operations over the existing workplace boundary."""
import json
import re
import csv
import io
from decimal import Decimal
from copy import deepcopy
from runtime.data_processing.table import MAX_BYTES, MAX_ROWS, _decode, transform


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
        return [{'name':'parse_csv_table','execution_type':'pure_computation','shared_output':True,
                 'description':'Parse bounded CSV text or a read_file result from an authorized visible binding. Supply the exact binding ID; schema_json maps every exact CSV header to string, integer or decimal. Missing values and malformed rows are rejected.',
                 'inputs':{'binding':'str','schema_json':'str'}},
                {'name':'table_to_rows','execution_type':'pure_computation','shared_output':True,
                 'description':'Render a bounded table as a JSON spreadsheet-row string. columns_json is a list of {column,header,type}, where type is text or number. Numeric precision is limited to 15 significant digits.',
                 'inputs':{'binding':'str','columns_json':'str'}},
                {'name':'process_table', 'execution_type':'pure_computation', 'shared_output':True,
                 'description':('Transform an authorized artifact-backed table binding. spec_json requires operation and missing (reject or drop). select uses columns; filter uses filters {column,operator,value}; sort uses sort {column,ascending}; group_aggregate uses group_by and aggregates {column,function,as} with sum/count/min/max; join uses join {keys,how,cardinality} and right_binding. derive uses derived rules: time_difference {start,end,as}, time_between {column,lower,upper,inclusive,as}, time_after {column,threshold,as}, or divide {numerator,denominator,scale,places,as}; every rule includes function. Times are HH:MM on the same day; divide uses half-even decimal rounding with 0–12 places. Output is an information-object reference.'),
                 'inputs':{'binding':'str','right_binding':'str','spec_json':'str'}}]

    def validate(self, name, args):
        if name in ('parse_csv_table','table_to_rows'):
            keys={'binding','schema_json' if name=='parse_csv_table' else 'columns_json'}
            if not isinstance(args,dict) or set(args)!=keys or any(not isinstance(x,str) for x in args.values()) or not args['binding']:raise ValueError('invalid table arguments')
            if len(args[next(k for k in keys if k!='binding')])>32000:raise ValueError('specification too large')
            return dict(args)
        if name != 'process_table' or not isinstance(args,dict) or set(args) != {'binding','right_binding','spec_json'} or any(not isinstance(x,str) for x in args.values()):
            raise ValueError('invalid table processing arguments')
        if not args['binding'] or len(args['spec_json']) > 32000: raise ValueError('binding and bounded specification required')
        spec=json.loads(args['spec_json'])
        if not isinstance(spec,dict) or spec.get('operation') not in ('select','filter','sort','group_aggregate','join','derive'): raise ValueError('unsupported table operation')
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
            if any(isinstance(x,dict) and x.get('action') in ('process_table','parse_csv_table','table_to_rows') for x in obj.get('provenance',[])):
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
        if name=='parse_csv_table':
            source=self.runtime.retrieve_binding(self.active_frame,args['binding'])
            if source.resolution!='resolved' or source.validity!='valid':raise ValueError('source binding unavailable')
            value=source.value
            if isinstance(value,dict) and value.get('status')=='completed':value=value.get('value')
            # read_file returns a file-result object; it has already been read and
            # authorized by the producing action. Never reopen its path here.
            if isinstance(value,dict) and set(value)=={'path','content'} and isinstance(value['path'],str):value=value['content']
            if not isinstance(value,str) or len(value.encode('utf-8'))>MAX_BYTES:raise ValueError('bounded CSV text required')
            schema=json.loads(args['schema_json']);reader=csv.DictReader(io.StringIO(value),skipinitialspace=True)
            if not isinstance(schema,dict) or not reader.fieldnames:raise ValueError('CSV schema required')
            names=[n.strip() for n in reader.fieldnames]
            if len(set(names))!=len(names) or set(names)!=set(schema):raise ValueError('CSV columns do not match schema')
            reader.fieldnames=names;rows=[]
            for record in reader:
                if len(rows)>=MAX_ROWS or None in record or any(v is None for v in record.values()):raise ValueError('invalid or oversized CSV')
                row={}
                for col,kind in schema.items():
                    value=record[col].strip()
                    if not value:raise ValueError('missing CSV value')
                    if kind=='integer':
                        if not re.fullmatch(r'-?\d{1,24}',value):raise ValueError('invalid CSV integer')
                        row[col]=int(value)
                    elif kind in ('string','decimal'):row[col]=value
                    else:raise ValueError('unsupported CSV column type')
                rows.append(row)
            table={'schema':schema,'rows':rows};_decode(table,'reject')
            return self._output(table,'dict','Parsed CSV table',execution_id,[args['binding']],{'schema':schema})
        if name=='table_to_rows':
            table,_=self._input(args['binding']);_decode(table,'reject');columns=json.loads(args['columns_json'])
            if not isinstance(columns,list) or not columns or len(columns)>64:raise ValueError('bounded columns required')
            if any(not isinstance(c,dict) or set(c)!={'column','header','type'} or c['column'] not in table['schema'] or not isinstance(c['header'],str) or not c['header'] or c['type'] not in ('text','number') for c in columns):raise ValueError('invalid spreadsheet columns')
            if any(c['header'].startswith(('=','+','-','@','\t','\r')) for c in columns):raise ValueError('unsafe spreadsheet header')
            if len({c['column'] for c in columns})!=len(columns) or len({c['header'] for c in columns})!=len(columns):raise ValueError('duplicate spreadsheet column')
            out=[[c['header'] for c in columns]]
            for record in table['rows']:
                row=[]
                for c in columns:
                    value=record[c['column']];kind=table['schema'][c['column']]
                    if c['type']=='number':
                        if kind not in ('integer','decimal'):raise ValueError('numeric spreadsheet column required')
                        number=Decimal(value)
                        if len(number.normalize().as_tuple().digits)>15:raise ValueError('spreadsheet number exceeds 15 significant digits')
                        value=int(value) if kind=='integer' else float(value)
                        if Decimal(str(value))!=number:raise ValueError('spreadsheet number cannot be represented safely')
                    elif kind!='string':raise ValueError('text spreadsheet column required')
                    elif value.startswith(('=','+','-','@','\t','\r')):value="'"+value
                    row.append(value)
                out.append(row)
            text=json.dumps(out,ensure_ascii=False,allow_nan=False)
            if len(text.encode('utf-8'))>MAX_BYTES:raise ValueError('spreadsheet rows too large')
            return self._output(text,'str','Spreadsheet rows JSON',execution_id,[args['binding']],{'columns':columns})
        left,left_ref=self._input(args['binding']);right=None;refs=[left_ref]
        if args['right_binding']:
            right,right_ref=self._input(args['right_binding']);refs.append(right_ref)
        spec=json.loads(args['spec_json']);output,meta=transform(left,spec,right)
        ref,size=self.runtime.store.artifact_store.put(output)
        record={'action':'process_table','execution_id':execution_id,'frame':self.active_frame,'input_refs':refs,'input_bindings':[args['binding']]+([args['right_binding']] if args['right_binding'] else []),'specification':deepcopy(spec),'output_ref':ref}
        from runtime.unified.information import InformationResolver
        data_ref=InformationResolver(self.runtime).register_derived(output,'dict','Derived table', [record],self._authorization(),force_artifact=True)
        record['data_ref']=data_ref
        return {'status':'completed','value':{'data_ref':data_ref,'artifact_ref':ref,'schema':output['schema'],'size_bytes':size,**meta,'provenance':record}}

    def _output(self,value,data_type,description,execution_id,bindings,specification):
        from runtime.unified.information import InformationResolver
        record={'action':'parse_csv_table' if data_type=='dict' else 'table_to_rows','execution_id':execution_id,'frame':self.active_frame,'input_bindings':bindings,'specification':deepcopy(specification)}
        data_ref=InformationResolver(self.runtime).register_derived(value,data_type,description,[record],self._authorization(),force_artifact=data_type=='dict')
        return {'status':'completed','value':{'data_ref':data_ref}}

    def poll(self,execution_id):raise KeyError('table operation completes synchronously')
