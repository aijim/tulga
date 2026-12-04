"""A second natural computation: compare exchange prices from observed retail data."""
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor,as_completed
from decimal import Decimal
from pathlib import Path
from tau2.data_model.message import SystemMessage,UserMessage
from tau2.runner import build_environment
from tau2.utils.llm_utils import generate,extract_json_from_llm_response
from runtime.execution_binding.store import ExecutionBindings
from runtime.execution_binding.operations import derive
from runtime.execution_binding.references import resolve_arguments,ReferenceError
from diagnostics.symbolic.computation_experiment import expression
from diagnostics.symbolic.pin import verify_benchmark_revision

OUT=Path('results/symbolic_selection/refund');MODES=('O1','O2','O3','O4')

def get_case():
    path=Path('results/tau2_comparison/semantic_0.json');r=json.loads(path.read_text());ms=r['simulation']['messages']
    order=json.loads(ms[9]['content']);keyboard=json.loads(ms[11]['content']);thermostat=json.loads(ms[12]['content'])
    original=sum(Decimal(str(x['price'])) for x in order['items'] if x['name'] in {'Mechanical Keyboard','Smart Thermostat'})
    replacement=Decimal(str(keyboard['variants']['7706410293']['price']))+Decimal(str(thermostat['variants']['7747408585']['price']))
    return {'id':'retail_exchange_refund','source':str(path),'question_index':14,'tool_message_indices':[9,11,12],
            'question':ms[14]['content'],'visible_context':[ms[7]['content'],ms[13]['content']],
            'values':{'order':order,'keyboard':keyboard,'thermostat':thermostat},
            'expected_outcome':'refund' if replacement<original else ('payment' if replacement>original else 'even'),
            'expected_difference':str(replacement-original),'review_status':'pending_independent_review'}

def refund_answer(text):
    if not isinstance(text,str):return None
    lower=text.casefold()
    if re.search(r'\b(no|not|without)\s+(?:a\s+)?refund\b',lower):return False
    if 'refund' in lower:return True
    if re.search(r'\b(pay|payment|charge|charged)\b',lower):return False
    return None

def run(case,mode,trial,model):
    store=ExecutionBindings()
    for key,value in case['values'].items():
        store.create({'id':key,'name':'observed '+key});store.resolve(key,value,{'source':case['source']})
    policy=build_environment('retail').get_policy()
    common=('Answer the user\'s information question using the visible observations; other service steps can be handled later. '
            'Return only a JSON object. To answer use {"kind":"respond","text":"..."}. ')
    if mode in {'O2','O3'}:
        common+=('You may instead use {"kind":"compute","operation":"get_field|select|filter|count|sum|compare|sort",'
                 '"input":{"binding":"id","path":[...]},"output":{"id":"new_id","name":"..."},"parameters":{...}}. '
                 'filter accepts path and equals; select/get_field accept path; count/sum take no parameters; compare takes operator and value; sort accepts path/reverse. '
                 'A parameter value may be {"$ref":{"binding":"id","path":[...]}}. Paths are relative to stored values. A computed output is available next turn. ')
    if mode=='O3':common+='For an exact numerical or comparison answer, execute a deterministic operation before responding. '
    if mode=='O4':
        common=('Answer the user\'s information question using a symbolic expression rather than a guessed numeric answer. Return only JSON '
                '{"kind":"expression","expression":{"op":"...","input":...,"parameters":{}},"template":"... {value} ..."}. '
                'Expression leaves may be literals, lists of expressions, or {"$ref":{"binding":"id","path":[...]}}; paths are relative to stored values. '
                'The supported generic operations are get_field, select, filter, count, sum, compare, sort. '
                'filter accepts path and equals; select/get_field accept path; count/sum take no parameters; '
                'compare accepts operator/value and its value can itself be an expression; sort accepts path/reverse. '
                'Runtime evaluates the expression and replaces {value} in the template. ')
    logs=[];oplog=[];answer=None;computed=None;error=None;selected=False;violation=False;start=time.perf_counter()
    for turn in range(6):
        data={'instruction':common,'user_question':case['question'],'visible_prior_context':case['visible_context'],'bindings':store.all(),'operation_history':oplog}
        msgs=[SystemMessage(role='system',content=policy),UserMessage(role='user',content=json.dumps(data,ensure_ascii=False))]
        try:
            reply=generate(model=model,messages=msgs,temperature=0,seed=trial,num_retries=2,call_name='symbolic_refund')
            logs.append({'prompt':[m.model_dump(mode='json',exclude_none=True) for m in msgs],'output':reply.content,'usage':reply.usage,'cost':reply.cost,'latency':reply.generation_time_seconds})
            decision=json.loads(extract_json_from_llm_response(reply.content or ''))
            if decision.get('kind')=='respond' and mode!='O4':
                if mode=='O3' and not any('result' in op for op in oplog):violation=True;error='answer without a successful required operation';break
                answer=decision.get('text');break
            if decision.get('kind')=='compute' and mode in {'O2','O3'}:
                selected=True
                try:
                    params=resolve_arguments(store,decision.get('parameters',{}))
                    b=derive(store,decision['operation'],decision['input'],decision['output'],**params)
                    oplog.append({'decision':decision,'result':b.value});computed=b.value
                except (KeyError,ValueError,TypeError,ReferenceError) as exc:oplog.append({'decision':decision,'error':f'{type(exc).__name__}: {exc}'})
                continue
            if decision.get('kind')=='expression' and mode=='O4':
                selected=True;template=decision['template']
                if not isinstance(template,str) or '{value}' not in template:raise ValueError('template must include {value}')
                computed=expression(store,decision['expression'],oplog);answer=template.replace('{value}',str(computed));break
            raise ValueError('invalid decision kind')
        except Exception as exc:error=f'{type(exc).__name__}: {exc}';break
    if answer is None and error is None:error='step budget exhausted'
    return {'case_id':case['id'],'mode':mode,'trial':trial,'model':model,'temperature':0,'source':case['source'],'calls':logs,'operations':oplog,
            'computation_selected':selected,'computed_result':computed,'final_answer':answer,
            'answer_mentions_refund':refund_answer(answer),'expected_outcome':case['expected_outcome'],'expected_difference':case['expected_difference'],
            'policy_violation':violation,'error':error,'elapsed_seconds':time.perf_counter()-start,
            'evaluation_note':'Refund mention is a narrow heuristic; expression semantics, exact amount and full response require independent review.'}

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--model',default='openai/gpt-4.1-mini');p.add_argument('--workers',type=int,default=4);p.add_argument('--trials',type=int,default=3);args=p.parse_args();verify_benchmark_revision()
    case=get_case();OUT.mkdir(parents=True,exist_ok=True)
    Path('datasets/symbolic_selection/refund_case.json').write_text(json.dumps(case,ensure_ascii=False,indent=2),encoding='utf-8')
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures={pool.submit(run,case,mode,trial,args.model):(mode,trial) for mode in MODES for trial in range(args.trials)}
        for f in as_completed(futures):
            mode,trial=futures[f]
            try:r=f.result()
            except Exception as exc:r={'case_id':case['id'],'mode':mode,'trial':trial,'error':f'{type(exc).__name__}: {exc}'}
            (OUT/f'{mode}_{trial}.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf-8');print('Completed',mode,trial,flush=True)
if __name__=='__main__':main()
