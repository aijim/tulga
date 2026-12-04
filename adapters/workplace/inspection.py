"""Bounded inspection of scoped runtime bindings; no task-specific extraction."""
import json
from copy import deepcopy
from runtime.artifacts.views import binding_view,get_path

class BindingInspectionBackend:
    def __init__(self):self.agent=None
    def list_capabilities(self):
        return [{'name':'inspect_binding','description':'Inspect a scoped binding. operation: describe, schema, preview, field, rows, filter, aggregate, search, or full. options is a JSON object string. Use path as an array of keys or indexes to select nested data. field supports offset >= 0 and limit 1..4000; rows/filter support offset >= 0 and limit 1..100. search requires a nonempty query and a path to a text value. Results are bounded and may be incomplete.','inputs':{'binding':'str','operation':'str','options':'str'}}]
    def validate(self,name,args):
        if name!='inspect_binding' or not isinstance(args,dict) or set(args)!={'binding','operation','options'} or any(not isinstance(x,str) for x in args.values()):raise ValueError('invalid inspection arguments')
        options=json.loads(args['options'])
        if not isinstance(options,dict):raise ValueError('options must be an object')
        op=args['operation']
        if op not in ('describe','schema','preview','field','rows','filter','aggregate','search','full'):raise ValueError('unknown inspection operation')
        if 'path' in options and (not isinstance(options['path'],list) or any(type(x) not in (str,int) or (type(x) is int and x<0) for x in options['path'])):raise ValueError('path must be an array of field names or non-negative indexes')
        if op in ('field','rows','filter'):
            limit=options.get('limit',1000 if op=='field' else 10);offset=options.get('offset',0);maximum=4000 if op=='field' else 100
            if type(offset) is not int or offset<0 or type(limit) is not int or not 1<=limit<=maximum:raise ValueError(f'{op} requires offset >= 0 and limit between 1 and {maximum}')
        if op=='search' and (not isinstance(options.get('query'),str) or not options['query']):raise ValueError('search requires a non-empty query and a path to a text field')
        return dict(args)
    def execute(self,name,args,execution_id):
        self.validate(name,args)
        if self.agent is None:raise ValueError('runtime is not attached')
        frame=self.agent.state.active_frame;r=self.agent.state.runtime;b=r.retrieve_binding(frame,args['binding'])
        if b.resolution!='resolved' or b.validity!='valid':raise ValueError('binding unavailable')
        value=deepcopy(b.value);op=args['operation'];o=json.loads(args['options']);base={'id':b.id,'name':b.name,'type':b.data_type,'meaning':b.meaning,'value':value}
        if op in ('describe','schema','preview'):result=binding_view(base,{'describe':'semantic','schema':'schema','preview':'preview'}[op])
        elif op=='field':
            value=get_path(value,o.get('path',[]));offset=o.get('offset',0);limit=o.get('limit',1000)
            if type(offset) is not int or type(limit) is not int or offset<0 or not 1<=limit<=4000:raise ValueError('invalid slice')
            if isinstance(value,(str,list)):result={'value':value[offset:offset+limit],'offset':offset,'total':len(value),'complete':offset==0 and len(value)<=limit}
            else:result={'value':value,'complete':True}
        elif op in ('rows','filter','aggregate'):
            rows=get_path(value,o.get('path',[]))
            if not isinstance(rows,list):raise ValueError('selected value is not a list')
            if op=='filter':
                field=o.get('field');target=o.get('equals');rows=[x for x in rows if isinstance(x,dict) and field in x and type(x[field]) is type(target) and x[field]==target]
            if op=='aggregate':
                operation=o.get('operation');field=o.get('field')
                if operation=='count':result={'count':len(rows)}
                elif operation in ('sum','min','max'):
                    nums=[x.get(field) for x in rows if isinstance(x,dict)]
                    if len(nums)!=len(rows) or not nums or any(type(x) not in (int,float) for x in nums):raise ValueError('numeric field required')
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
            text=get_path(value,o.get('path',[]));query=o.get('query')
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
