"""Bounded, explicitly partial semantic views over exact runtime values."""
import json
from copy import deepcopy

def schema(value,depth=0):
    if depth>=2:return type(value).__name__
    if isinstance(value,dict):return {'type':'object','field_count':len(value),'fields':{str(k):schema(v,depth+1) for k,v in list(value.items())[:20]},'fields_omitted':max(0,len(value)-20)}
    if isinstance(value,list):return {'type':'array','length':len(value),'sample_item_type':type(value[0]).__name__ if value else None}
    return {'type':type(value).__name__,'length':len(value) if isinstance(value,str) else None}

def preview(value,depth=0):
    if depth>=3 and isinstance(value,(dict,list)):return '<nested value omitted>'
    if isinstance(value,str):return value[:256]+('…[truncated]' if len(value)>256 else '')
    if isinstance(value,dict):
        result={str(k):preview(v,depth+1) for k,v in list(value.items())[:8]}
        if len(value)>8:result['__omitted_fields__']=len(value)-8
        return result
    if isinstance(value,list):return [preview(x,depth+1) for x in value[:5]]+([f'<{len(value)-5} items omitted>'] if len(value)>5 else [])
    return deepcopy(value)

def binding_view(binding,mode='auto',max_inline_bytes=4096,paths=None):
    b=deepcopy(binding);value=b.pop('value',None);size=len(json.dumps(value,ensure_ascii=False,default=str).encode('utf-8'))
    if mode=='auto':mode='full' if size<=max_inline_bytes else 'preview'
    result={**b,'view':mode,'size_bytes':size}
    if mode=='identity':return {k:result.get(k) for k in ('id','name','type','view','size_bytes')}
    if mode=='semantic':return result
    if mode=='schema':result.update(schema=schema(value),complete=False);return result
    if mode=='summary':result.update(summary={'type':type(value).__name__,'length':len(value) if isinstance(value,(dict,list,str)) else None},complete=False);return result
    if mode=='preview':result.update(schema=schema(value),preview=preview(value),complete=False,notice='Partial view; inspect the binding for omitted values.');return result
    if mode=='projection':
        if not isinstance(paths,list):raise ValueError('projection paths required')
        result['projection']={str(path):get_path(value,path) for path in paths};result['complete']=False;return result
    if mode=='full':result.update(value=value,complete=True);return result
    raise ValueError('unknown view')

def get_path(value,path):
    if not isinstance(path,list):raise ValueError('path must be an array')
    for part in path:
        if isinstance(value,dict) and isinstance(part,str) and part in value:value=value[part]
        elif isinstance(value,list) and type(part) is int and 0<=part<len(value):value=value[part]
        else:raise ValueError('field not found')
    return deepcopy(value)
