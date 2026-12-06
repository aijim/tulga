"""Bounded inspection of scoped runtime bindings; no task-specific extraction."""
import json
from copy import deepcopy
from tulga.runtime.artifacts.views import binding_view,get_path

_OPERATIONS=('describe','schema','preview','field','rows','filter','aggregate','search','full')

def _select(value,path):
    try:return get_path(value,path)
    except ValueError as exc:
        fields=sorted(str(k) for k in value)[:20] if isinstance(value,dict) else []
        hint=f'; available root fields: {fields}' if fields else ''
        raise ValueError(f'inspection path {path!r} not found{hint}') from exc

def _table_rows(value):
    # Match the existing table contract, not arbitrary records containing a rows key.
    if not isinstance(value,dict) or set(value)!={'schema','rows'}:return None
    schema=value['schema'];rows=value['rows']
    if not isinstance(schema,dict) or not schema or not isinstance(rows,list):return None
    if any(not isinstance(k,str) or not k or v not in ('string','integer','decimal','boolean') for k,v in schema.items()):return None
    if any(not isinstance(row,dict) or set(row)!=set(schema) for row in rows):return None
    return rows

class BindingInspectionBackend:
    def __init__(self):self.agent=None
    def list_capabilities(self):
        return [{'name':'inspect_binding','execution_type':'mutable_read','description':(
            'Inspect an authorized binding. options is a JSON object encoded as a string. '
            'Operations: describe, schema, preview, full use {}; field uses optional path, offset, limit '
            '(limit 1..4000, default 1000); rows uses optional path, offset, limit '
            '(limit 1..100, default 10); filter requires field and equals, with optional path, offset, limit '
            '(limit 1..100); aggregate requires operation (count, sum, min, max), '
            'and field for sum/min/max, with optional path; search requires query and optional path. '
            'Offsets default to 0. path is an array of keys or non-negative indexes, defaulting to the root. '
            'For rows, filter and aggregate, a table matching the schema/rows table contract uses its rows by default; '
            'an explicit path always selects exactly that path. Filter uses exact typed equality. '
            'Results are limited to 16000 JSON bytes and may be incomplete.'),
            'inputs':{'binding':'str','operation':'str','options':'str'}}]
    def validate(self,name,args):
        if name!='inspect_binding' or not isinstance(args,dict) or set(args)!={'binding','operation','options'} or any(not isinstance(x,str) for x in args.values()):raise ValueError('invalid inspection arguments')
        try:options=json.loads(args['options'])
        except json.JSONDecodeError as exc:raise ValueError('inspection options must be a valid JSON object string') from exc
        if not isinstance(options,dict):raise ValueError('options must be an object')
        op=args['operation']
        if op not in _OPERATIONS:raise ValueError(f'unknown inspection operation {op!r}; available operations: {", ".join(_OPERATIONS)}')
        if 'path' in options and (not isinstance(options['path'],list) or any(type(x) not in (str,int) or (type(x) is int and x<0) for x in options['path'])):raise ValueError('path must be an array of field names or non-negative indexes')
        if op in ('field','rows','filter'):
            limit=options.get('limit',1000 if op=='field' else 10);offset=options.get('offset',0);maximum=4000 if op=='field' else 100
            if type(offset) is not int or offset<0 or type(limit) is not int or not 1<=limit<=maximum:raise ValueError(f'{op} requires offset >= 0 and limit between 1 and {maximum}')
        if op=='search' and (not isinstance(options.get('query'),str) or not options['query']):raise ValueError('search requires a non-empty query and a path to a text field')
        if op in ('filter','aggregate'):
            allowed={'path','field','equals','offset','limit'} if op=='filter' else {'path','operation','field'}
            unsupported=set(options)-allowed
            if unsupported:
                detail='; aggregate requires operation (count, sum, min, max) and field for sum/min/max' if op=='aggregate' else '; filter requires field and equals'
                raise ValueError(f'{op} unsupported options: {sorted(unsupported)}; supported options: {sorted(allowed)}{detail}')
            if op=='filter' and (not isinstance(options.get('field'),str) or not options['field'] or 'equals' not in options):raise ValueError('filter requires field (non-empty string) and equals (exact typed value)')
            if op=='aggregate':
                method=options.get('operation')
                if method not in ('count','sum','min','max'):raise ValueError('aggregate requires operation: count, sum, min, or max')
                if method!='count' and (not isinstance(options.get('field'),str) or not options['field']):raise ValueError(f'aggregate {method} requires field (non-empty string)')
        return dict(args)
    def execute(self,name,args,execution_id):
        self.validate(name,args)
        if self.agent is None:raise ValueError('runtime is not attached')
        frame=self.agent.state.active_frame;r=self.agent.state.runtime;b=r.retrieve_binding(frame,args['binding'])
        if b.resolution!='resolved' or b.validity!='valid':raise ValueError('binding unavailable')
        value=deepcopy(b.value);op=args['operation'];o=json.loads(args['options']);base={'id':b.id,'name':b.name,'type':b.data_type,'meaning':b.meaning,'value':value}
        if op in ('describe','schema','preview'):result=binding_view(base,{'describe':'semantic','schema':'schema','preview':'preview'}[op])
        elif op=='field':
            value=_select(value,o.get('path',[]));offset=o.get('offset',0);limit=o.get('limit',1000)
            if type(offset) is not int or type(limit) is not int or offset<0 or not 1<=limit<=4000:raise ValueError('invalid slice')
            if isinstance(value,(str,list)):result={'value':value[offset:offset+limit],'offset':offset,'total':len(value),'complete':offset==0 and len(value)<=limit}
            else:result={'value':value,'complete':True}
        elif op in ('rows','filter','aggregate'):
            rows=_select(value,o.get('path',[]))
            if 'path' not in o:
                table_rows=_table_rows(rows)
                if table_rows is not None:rows=table_rows
            if not isinstance(rows,list):
                fields=sorted(str(k) for k in rows)[:20] if isinstance(rows,dict) else []
                hint='; available fields: '+', '.join(fields) if fields else ''
                if isinstance(rows,dict) and isinstance(rows.get('rows'),list):hint+='; select the list with path ["rows"]'
                raise ValueError(f'{op} requires a list; selected type: {type(rows).__name__}{hint}')
            if op=='filter':
                field=o.get('field');target=o.get('equals')
                if rows and all(isinstance(x,dict) for x in rows) and not any(field in x for x in rows):
                    fields=sorted({str(k) for x in rows for k in x})[:20]
                    raise ValueError(f'filter field {field!r} not found; available fields: {fields}')
                rows=[x for x in rows if isinstance(x,dict) and field in x and type(x[field]) is type(target) and x[field]==target]
            if op=='aggregate':
                operation=o.get('operation');field=o.get('field')
                if operation=='count':result={'count':len(rows)}
                elif operation in ('sum','min','max'):
                    nums=[x.get(field) for x in rows if isinstance(x,dict)]
                    if len(nums)!=len(rows) or not nums or any(type(x) not in (int,float) for x in nums):raise ValueError(f'aggregate {operation} requires non-empty rows with numeric field {field!r}')
                    if operation=='sum' and any(type(x) is float for x in nums):
                        from decimal import Decimal
                        result={'value':str(sum((Decimal(str(x)) for x in nums),Decimal(0))),'numeric_representation':'decimal_string'}
                    else:result={'value':{'sum':sum,'min':min,'max':max}[operation](nums)}
                else:raise ValueError('unsupported aggregate')
            else:
                offset=o.get('offset',0);limit=o.get('limit',10)
                if type(offset) is not int or type(limit) is not int or offset<0 or not 1<=limit<=100:raise ValueError('invalid row range')
                result={'rows':rows[offset:offset+limit],'offset':offset,'total':len(rows),'complete':offset==0 and len(rows)<=limit}
        elif op=='search':
            text=_select(value,o.get('path',[]));query=o.get('query')
            if not isinstance(text,str) or not isinstance(query,str) or not query:raise ValueError('search requires a non-empty query and a path to a text field; inspect schema to choose the path')
            import re
            iterator=re.finditer(re.escape(query),text,re.IGNORECASE);matches=[]
            for match in iterator:
                matches.append({'offset':match.start(),'excerpt':text[max(0,match.start()-80):match.end()+80]})
                if len(matches)==20:break
            result={'matches':matches,'complete':next(iterator,None) is None}
        else:result={'value':value,'complete':True}
        if len(json.dumps(result,ensure_ascii=False,default=str).encode('utf-8'))>16000:raise ValueError('result exceeds 16000 bytes; request a smaller slice')
        r.agent_state.setdefault('__inspection_log__',[]).append({'execution_id':execution_id,'binding':b.id,'operation':op,'options':o})
        return {'status':'completed','value':result}
    def poll(self,execution_id):raise KeyError('inspection completes synchronously')
