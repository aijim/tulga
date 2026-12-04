"""Candidate grounding on saved decision points. Labels are retrospective, never prompt inputs."""
import argparse,json,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
from tau2.data_model.message import SystemMessage,UserMessage
from tau2.runner import build_environment
from tau2.utils.llm_utils import generate,extract_json_from_llm_response
from diagnostics.symbolic.reference_experiment import CASES,make_store,evaluate
from diagnostics.symbolic.pin import verify_benchmark_revision

OUT=Path('results/candidate_grounding')
def nodes(value,path=()):
    yield path,value
    if isinstance(value,dict):
        for k,v in value.items(): yield from nodes(v,path+(k,))
    elif isinstance(value,list):
        for i,v in enumerate(value): yield from nodes(v,path+(i,))

def candidates(case,tool):
    schema=tool.openai_schema['function']['parameters']; result={}; lookup={}; number=0
    for param,spec in schema.get('properties',{}).items():
        typ=spec.get('type'); typ=spec.get('items',{}).get('type') if typ=='array' else typ
        if typ not in ('string','integer','number','boolean'): continue
        entries=[]
        for b in case['bindings']:
            for path,value in nodes(b['value']):
                compatible=(typ=='string' and isinstance(value,str) or typ=='integer' and type(value) is int or typ=='number' and type(value) in (int,float) or typ=='boolean' and type(value) is bool)
                # Native schema type compatibility, narrowed by identifier field name for tractability.
                if not compatible or not path: continue
                if 'id' in param.lower() and 'id' not in str(path[-1]).lower(): continue
                number+=1; cid=f'c{number}'; entry={'id':cid,'binding':b['id'],'path':list(path),'value':value,'source':b.get('name','observed tool result')}
                entries.append(entry);lookup[cid]=(param,value,b['id'],list(path))
        result[param]=entries
    return result,lookup

def resolve_candidates(value,param,lookup,used):
    if isinstance(value,dict) and set(value)=={'$candidate'}:
        cid=value['$candidate']; entry=lookup.get(cid)
        if not entry or entry[0]!=param: raise ValueError('invalid candidate for parameter: '+str(cid))
        used.append(cid);return entry[1]
    if isinstance(value,list): return [resolve_candidates(v,param,lookup,used) for v in value]
    if isinstance(value,dict): return {k:resolve_candidates(v,param,lookup,used) for k,v in value.items()}
    return value

def run(case,mode,model):
    env=build_environment('retail');tool=next(t for t in env.get_tools() if t.name==case['tool_name']); cs,lookup=candidates(case,tool)
    prompt_candidates={}
    for param,entries in cs.items():
        prompt_candidates[param]=[{k:v for k,v in e.items() if k in (('id','binding','path','value','source') if mode=='G4' else ('id','binding','path','value'))} for e in entries]
    ins='Prepare arguments for the named native tool using only visible context. Return JSON {"name":"tool name","arguments":{...}}. Do not assume unseen facts. '
    if mode=='G1':ins+='Use literal arguments.'
    if mode=='G2':ins+='You may use literals or {"$ref":{"binding":"id","path":[...]}} anywhere in arguments.'
    if mode in ('G3','G4'):ins+='For acquired values select an appropriate candidate as {"$candidate":"c1"}; use literals for user-provided values or if no candidate fits. Do not guess when ambiguous.'
    data={'instruction':ins,'tool_schema':tool.openai_schema,'conversation':case['conversation'],'bindings':[{ 'id':b['id'],'value':b['value']} for b in case['bindings']]}
    if mode in ('G3','G4'):data['candidates']=prompt_candidates
    messages=[SystemMessage(role='system',content=env.get_policy()),UserMessage(role='user',content=json.dumps(data,ensure_ascii=False))]
    record={'case_id':case['case_id'],'task_id':case['task_id'],'condition':mode,'model':model,'prompt':[m.model_dump(mode='json',exclude_none=True) for m in messages],'candidate_counts':{k:len(v) for k,v in cs.items()},'candidate_recall':{},'review_status':'pending_independent_review'}
    for param,expected in case['recorded_arguments'].items():
        vals=expected if isinstance(expected,list) else [expected]
        record['candidate_recall'][param]=[any(type(e['value']) is type(v) and e['value']==v for e in cs.get(param,[])) for v in vals]
    start=time.perf_counter()
    try:
        reply=generate(model=model,messages=messages,temperature=0,num_retries=2,call_name='candidate_grounding');record.update(output=reply.content,usage=reply.usage,model_latency=reply.generation_time_seconds)
        proposal=json.loads(extract_json_from_llm_response(reply.content or ''));record['proposal']=proposal;used=[]
        if mode in ('G3','G4'):
            proposal={**proposal,'arguments':{k:resolve_candidates(v,k,lookup,used) for k,v in proposal['arguments'].items()}}
        record['candidate_selections']=used;record['evaluation']=evaluate(case,'R1' if mode in ('G1','G3','G4') else 'R2',proposal,tool)
    except Exception as exc:record['error']=f'{type(exc).__name__}: {exc}'
    record['elapsed_seconds']=time.perf_counter()-start
    OUT.mkdir(parents=True,exist_ok=True);(OUT/f'{mode}_{case["case_id"]}.json').write_text(json.dumps(record,ensure_ascii=False,indent=2));return mode,case['case_id']

def main():
    p=argparse.ArgumentParser();p.add_argument('--model',default='openai/gpt-4.1-mini');p.add_argument('--workers',type=int,default=5);p.add_argument('--limit',type=int);a=p.parse_args();verify_benchmark_revision()
    cases=[json.loads(x) for x in CASES.read_text().splitlines() if x][:a.limit]
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        for f in as_completed([pool.submit(run,c,m,a.model) for c in cases for m in ('G1','G2','G3','G4')]):print('Completed',f.result(),flush=True)
if __name__=='__main__':main()
