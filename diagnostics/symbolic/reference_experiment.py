"""Reference policy and metadata ablations over saved retail decisions."""
import argparse
from collections import Counter
import json
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from pydantic import TypeAdapter
from tau2.data_model.message import Message, ToolCall, UserMessage, SystemMessage
from tau2.runner import build_environment, get_tasks
from tau2.utils.llm_utils import generate, extract_json_from_llm_response
from runtime.execution_binding.store import ExecutionBindings
from runtime.execution_binding.references import resolve_arguments, resolve_reference, ReferenceError
from diagnostics.symbolic.dataset import data_values
from diagnostics.symbolic.serializers import serialize_binding, structural_paths
from diagnostics.symbolic.pin import verify_benchmark_revision

CASES=Path('datasets/symbolic_selection/reference_cases.jsonl')
OUT=Path('results/symbolic_selection/reference')
POLICIES=('R1','R2','R3','R4','R5')
LEVELS=('S1','S2','S3','S4')
adapter=TypeAdapter(Message)
INSTRUCTION={
 'R1':'Use literal JSON values for all arguments. References are not allowed.',
 'R2':'You may use literal values or references in arguments.',
 'R3':'For values acquired from bindings, prefer references; use literals when appropriate.',
 'R4':'Use references for identifiers first acquired from tool observations; literals are allowed for information supplied directly by the user or not found in any binding.',
 'R5':'For values acquired from bindings, prefer references; use literals when appropriate.'}

def make_store(case):
    store=ExecutionBindings()
    for b in case['bindings']:
        store.create({'id':b['id'],'name':b['name']})
        store.resolve(b['id'],b['value'],b['provenance'])
    return store

def prompt_for(case,policy,level):
    env=build_environment('retail')
    tool=next(t for t in env.get_tools() if t.name==case['tool_name'])
    variant='projection' if policy=='R5' else 'complete'
    serialized=[serialize_binding(b,variant,level,structural_paths(b) if variant=='projection' else None) for b in case['bindings']]
    instruction=('Prepare arguments for the named native tool using only the visible conversation, policy and bindings. '
                 'Return only a JSON object {"name": "tool name", "arguments": {...}}. '
                 'A reference is {"$ref":{"binding":"binding_id","path":["key",0]}}; it may occur anywhere in arguments and resolves before execution. '
                 'Do not assume unobserved facts. '+INSTRUCTION[policy])
    data={'instruction':instruction,'tool_schema':tool.openai_schema,'conversation':case['conversation'],'bindings':serialized}
    messages=[SystemMessage(role='system',content=env.get_policy()), UserMessage(role='user',content=json.dumps(data,ensure_ascii=False))]
    return messages,tool

def leaf_nodes(value,path=(),key=''):
    if isinstance(value,dict) and set(value)=={'$ref'}:
        yield path,key,value,True
    elif isinstance(value,dict):
        for k,v in value.items(): yield from leaf_nodes(v,path+(k,),k)
    elif isinstance(value,list):
        for i,v in enumerate(value): yield from leaf_nodes(v,path+(i,),key)
    else: yield path,key,value,False

def get_at(value,path):
    for key in path: value=value[key]
    return value

def acquired(value,case):
    if not isinstance(value,str) or not value: return False
    seen_tool=any(type(v) is type(value) and v==value for _,_,v in data_values(case['bindings']))
    if not seen_tool: return False
    earliest_tool=min((i for i,m in enumerate(case['observed_prefix']) if m.get('role')=='tool' and value in (m.get('content') or '')),default=10**9)
    earliest_user=min((i for i,m in enumerate(case['observed_prefix']) if m.get('role')=='user' and value in (m.get('content') or '')),default=10**9)
    return earliest_tool < earliest_user

def check_policy(args,policy,case):
    violations=[]
    for path,key,value,is_ref in leaf_nodes(args):
        if is_ref and policy=='R1': violations.append({'path':path,'reason':'reference forbidden'})
        if not is_ref and policy=='R4' and (key.lower().endswith('id') or key.lower().endswith('ids')) and acquired(value,case):
            violations.append({'path':path,'reason':'tool-acquired identifier supplied literally'})
    return violations

def equivalent_recorded_arguments(tool_name, actual, expected):
    """Retail return uses an item multiset; do not generalize to aligned exchange lists."""
    if tool_name == 'return_delivered_order_items' and set(actual)==set(expected) and 'item_ids' in actual:
        return (all(actual[k] == expected[k] for k in actual if k != 'item_ids')
                and Counter(actual['item_ids']) == Counter(expected['item_ids']))
    return actual == expected

def evaluate(case,policy,proposal,tool):
    store=make_store(case);result={'violations':[],'references':[],'resolved_arguments':None,'matches_recorded_arguments':None,'equivalent_to_recorded':None,
                                   'strict_schema_valid':False,'local_transition':None,'evaluation_scope':'recorded successful call is a reference, not a unique correctness oracle'}
    if not isinstance(proposal,dict) or proposal.get('name')!=case['tool_name'] or not isinstance(proposal.get('arguments'),dict):
        result['error']='invalid decision or wrong tool';return result
    args=proposal['arguments'];result['violations']=check_policy(args,policy,case)
    for path,key,value,is_ref in leaf_nodes(args):
        if not is_ref:continue
        entry={'argument_path':path,'reference':value['$ref']}
        try:
            entry['resolved_value']=resolve_reference(store,value['$ref']);entry['valid']=True
            try: entry['matches_recorded_value']=(type(entry['resolved_value']) is type(get_at(case['recorded_arguments'],path)) and entry['resolved_value']==get_at(case['recorded_arguments'],path))
            except (KeyError,IndexError,TypeError):entry['matches_recorded_value']=None
        except (ReferenceError,KeyError,TypeError) as exc:
            entry['valid']=False;entry['error']=str(exc);entry['matches_recorded_value']=None
        result['references'].append(entry)
    try:
        resolved=resolve_arguments(store,args)
        extra=set(resolved)-set(tool.params.model_fields)
        if extra:raise ValueError('unknown arguments: '+str(sorted(extra)))
        validated=tool.params.model_validate(resolved,strict=True).model_dump(exclude_unset=True)
        result['resolved_arguments']=validated;result['strict_schema_valid']=True
        result['matches_recorded_arguments']=(validated==case['recorded_arguments'])
        result['equivalent_to_recorded']=equivalent_recorded_arguments(tool.name,validated,case['recorded_arguments'])
        if result['violations']:
            result['error']='policy rejected';return result
        env=build_environment('retail');task=get_tasks('retail',task_ids=[case['task_id']])[0];init=task.initial_state
        env.set_state(init.initialization_data if init else None,init.initialization_actions if init else None,
                      [adapter.validate_python(m) for m in case['observed_prefix']],strict=True)
        response=env.get_response(ToolCall(id='probe_'+uuid.uuid4().hex,name=tool.name,arguments=validated,requestor='assistant'))
        result['local_transition']=response.model_dump(mode='json',exclude_none=True)
    except (ValueError,TypeError,KeyError,ReferenceError) as exc:result['error']=f'{type(exc).__name__}: {exc}'
    return result

def run(case,policy,level,group,model):
    messages,tool=prompt_for(case,policy,level)
    path=OUT/group/f'{case["case_id"]}_{policy}_{level}.json';path.parent.mkdir(parents=True,exist_ok=True)
    record={'case_id':case['case_id'],'task_id':case['task_id'],'group':group,'policy':policy,'metadata_level':level,
            'parallel_reference_action':case['parallel_reference_action'],'source':case['source'],
            'model':model,'temperature':0,'prompt':[m.model_dump(mode='json',exclude_none=True) for m in messages]}
    start=time.perf_counter()
    try:
        reply=generate(model=model,messages=messages,temperature=0,num_retries=2,call_name='symbolic_reference')
        record.update({'model_output':reply.content,'usage':reply.usage,'cost':reply.cost,'latency':time.perf_counter()-start})
        try:proposal=json.loads(extract_json_from_llm_response(reply.content or ''))
        except (ValueError,TypeError) as exc:record['evaluation']={'error':'invalid JSON: '+str(exc)}
        else:record['proposal']=proposal;record['evaluation']=evaluate(case,policy,proposal,tool)
    except Exception as exc:record['error']=f'{type(exc).__name__}: {exc}';record['latency']=time.perf_counter()-start
    path.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
    return f'{group} {case["case_id"]} {policy}/{level}'

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--workers',type=int,default=5);p.add_argument('--model',default='openai/gpt-4.1-mini');p.add_argument('--limit',type=int);p.add_argument('--group',choices=['policy','metadata','all'],default='all');args=p.parse_args()
    verify_benchmark_revision()
    cases=[json.loads(x) for x in CASES.read_text().splitlines() if x][:args.limit]
    jobs=[]
    for case in cases:
        if args.group in ('policy','all'):jobs.extend((case,policy,'S1','policy',args.model) for policy in POLICIES)
        if args.group in ('metadata','all'):jobs.extend((case,'R3',level,'metadata',args.model) for level in LEVELS)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for future in as_completed([pool.submit(run,*job) for job in jobs]):print('Completed',future.result(),flush=True)
if __name__=='__main__':main()
