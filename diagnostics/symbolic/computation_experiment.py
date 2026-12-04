"""One natural retail counting requirement; repeated trials are not independent tasks."""
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from tau2.data_model.message import SystemMessage,UserMessage
from tau2.runner import build_environment
from tau2.utils.llm_utils import generate,extract_json_from_llm_response
from runtime.execution_binding.store import ExecutionBindings
from runtime.execution_binding.operations import derive
from runtime.execution_binding.references import resolve_reference,resolve_arguments,ReferenceError
from diagnostics.symbolic.pin import verify_benchmark_revision

OUT=Path('results/symbolic_selection/computation')
MODES=('O1','O2','O3','O4')

def get_case():
    path=Path('results/tau2_comparison/history_2.json');r=json.loads(path.read_text());ms=r['simulation']['messages']
    for i,m in enumerate(ms):
        if m.get('role')!='tool' or m.get('error'):continue
        try:value=json.loads(m.get('content') or '')
        except (ValueError,TypeError):continue
        if isinstance(value,dict) and value.get('name')=='T-Shirt' and isinstance(value.get('variants'),dict):
            return {'id':'retail_available_variants','source':str(path),'user_message_index':1,'tool_message_index':i,
                    'question':ms[1]['content'],'product':value,'expected_count':sum(v.get('available') is True for v in value['variants'].values()),
                    'review_status':'pending_independent_review'}
    raise ValueError('observed case not found')

def expression(store,expr,trace):
    if isinstance(expr,list):return [expression(store,x,trace) for x in expr]
    if isinstance(expr,(str,int,float,bool)) or expr is None:return expr
    if not isinstance(expr,dict):raise ValueError('expression must be an object')
    if set(expr)=={'$ref'}:return resolve_reference(store,expr['$ref'])
    if set(expr)-{'op','input','parameters'} or 'op' not in expr or 'input' not in expr:raise ValueError('invalid expression')
    source=expression(store,expr['input'],trace)
    params=expr.get('parameters',{})
    if not isinstance(params,dict):raise ValueError('parameters must be an object')
    params={k:expression(store,v,trace) if isinstance(v,dict) and ('$ref' in v or 'op' in v) else v for k,v in params.items()}
    temp=f'expr_in_{len(trace)}';out=f'expr_out_{len(trace)}'
    store.create({'id':temp,'name':'expression input'});store.resolve(temp,source,{'source':'expression'})
    b=derive(store,expr['op'],{'binding':temp,'path':[]},{'id':out,'name':'expression output'},**params)
    trace.append({'operation':expr['op'],'parameters':params,'result':b.value})
    return b.value

def render_number(text,expected):
    values=re.findall(r'(?<![\w.])-?\d+(?:\.\d+)?(?![\w.])',text or '')
    if not values:return None
    try:return all(float(v)==expected for v in values)
    except ValueError:return None

def run(case,mode,trial,model):
    store=ExecutionBindings();store.create({'id':'product','name':'observed product'});store.resolve('product',case['product'],{'source':case['source'],'message_index':case['tool_message_index']})
    policy=build_environment('retail').get_policy()
    common=('Respond to the user question using the visible observation. Focus on the numeric availability question; other requested service can be handled later. '
            'Return only a JSON object. To answer use {"kind":"respond","text":"..."}. ')
    if mode in {'O2','O3'}:
        common+=('You may instead use {"kind":"compute","operation":"get_field|select|filter|count|sum|compare|sort",'
                 '"input":{"binding":"id","path":[...]},"output":{"id":"new_id","name":"..."},"parameters":{...}}. '
                 'filter parameters are {"path":["field"],"equals":"value"}; select/get_field accept a path; count/sum accept none; '
                 'compare accepts operator and value; sort accepts path and reverse. The input path is relative to the binding value; do not prepend a value field. A computed output is available in the next turn. ')
    if mode=='O3':common+='For an exact numeric answer, you must execute a deterministic operation before responding. '
    if mode=='O4':
        common=('Answer the user question using a symbolic expression, not a guessed numeric answer. Return only JSON '
                '{"kind":"expression","expression":{"op":"...","input":...,"parameters":{}},"template":"... {value} ..."}. '
                'Expression leaves are {"$ref":{"binding":"id","path":[...]}}. Paths are relative to the stored binding value; do not prepend a value field. '
                'Supported operations are get_field, select, filter, count, sum, compare and sort. '
                'filter parameters are {"path":["field"],"equals":"value"}; count/sum accept no parameters; '
                'select/get_field use path, compare uses operator/value, and sort uses path/reverse. '
                'The runtime evaluates the expression and replaces {value} in the template. ')
    logs=[];oplog=[];answer=None;result=None;error=None;violation=False;attempted=False;start=time.perf_counter()
    for turn in range(5):
        data={'instruction':common,'user_question':case['question'],'bindings':store.all(),'operation_history':oplog}
        msgs=[SystemMessage(role='system',content=policy),UserMessage(role='user',content=json.dumps(data,ensure_ascii=False))]
        try:
            reply=generate(model=model,messages=msgs,temperature=0,seed=trial,num_retries=2,call_name='symbolic_computation')
            logs.append({'prompt':[m.model_dump(mode='json',exclude_none=True) for m in msgs],'output':reply.content,'usage':reply.usage,'cost':reply.cost,'latency':reply.generation_time_seconds})
            decision=json.loads(extract_json_from_llm_response(reply.content or ''))
            if decision.get('kind')=='respond' and mode!='O4':
                if mode=='O3' and not any('result' in op for op in oplog):violation=True;error='numeric answer without a successful required operation';break
                answer=decision.get('text');break
            if decision.get('kind')=='compute' and mode in {'O2','O3'}:
                attempted=True
                params=decision.get('parameters',{})
                if not isinstance(params,dict):raise ValueError('parameters must be an object')
                try:
                    b=derive(store,decision['operation'],decision['input'],decision['output'],**params)
                    oplog.append({'decision':decision,'result':b.value});result=b.value
                except (KeyError,ValueError,TypeError,ReferenceError) as exc:
                    oplog.append({'decision':decision,'error':f'{type(exc).__name__}: {exc}'})
                continue
            if decision.get('kind')=='expression' and mode=='O4':
                attempted=True
                expr=decision['expression'];template=decision['template']
                if not isinstance(template,str) or '{value}' not in template:raise ValueError('template must include {value}')
                result=expression(store,expr,oplog);answer=template.replace('{value}',str(result));break
            raise ValueError('invalid decision kind')
        except Exception as exc:error=f'{type(exc).__name__}: {exc}';break
    if answer is None and error is None:error='step budget exhausted'
    numbers=render_number(answer,case['expected_count']) if isinstance(answer,str) else None
    return {'case_id':case['id'],'mode':mode,'trial':trial,'model':model,'temperature':0,'source':case['source'],'user_message_index':case['user_message_index'],
            'tool_message_index':case['tool_message_index'],'calls':logs,'operations':oplog,'computation_selected':attempted,
            'computed_result':result,'computed_result_matches':type(result) is int and result==case['expected_count'] if oplog else None,
            'final_answer':answer,'answer_numeric_match':numbers,'expected_count':case['expected_count'],
            'policy_violation':violation,'error':error,'elapsed_seconds':time.perf_counter()-start,
            'evaluation_note':'Exact numeric match is a narrow check; relevance and user-facing correctness require independent review.'}

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--model',default='openai/gpt-4.1-mini');p.add_argument('--workers',type=int,default=4);p.add_argument('--trials',type=int,default=3);args=p.parse_args()
    verify_benchmark_revision()
    case=get_case();OUT.mkdir(parents=True,exist_ok=True)
    Path('datasets/symbolic_selection/computation_case.json').write_text(json.dumps(case,ensure_ascii=False,indent=2),encoding='utf-8')
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures={pool.submit(run,case,mode,trial,args.model):(mode,trial) for mode in MODES for trial in range(args.trials)}
        for f in as_completed(futures):
            mode,trial=futures[f]
            try:r=f.result()
            except Exception as exc:r={'case_id':case['id'],'mode':mode,'trial':trial,'error':f'{type(exc).__name__}: {exc}'}
            (OUT/f'{mode}_{trial}.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf-8')
            print('Completed',mode,trial,flush=True)
if __name__=='__main__':main()
