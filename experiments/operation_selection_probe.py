"""Model selects generic operations on observed product-shaped tool results."""
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from tau2.data_model.message import UserMessage
from tau2.utils.llm_utils import generate, extract_json_from_llm_response
from runtime.execution_binding.store import ExecutionBindings
from runtime.execution_binding.operations import derive

def cases():
    result=[]
    for task in range(5):
        path=Path(f'results/tau2_comparison/history_{task}.json')
        r=json.loads(path.read_text())
        for i,m in enumerate(r['simulation']['messages']):
            if m.get('role')!='tool' or m.get('error'): continue
            try: value=json.loads(m.get('content') or '')
            except (ValueError,TypeError): continue
            if isinstance(value,dict) and isinstance(value.get('variants'),dict) and value['variants']:
                result.append({'case_id':f't{task}_available_count','source':str(path),'message_index':i,'value':value})
                break
    if len(result)!=5: raise RuntimeError(f'expected 5 cases, got {len(result)}')
    return result

def run(case):
    prompt=('Plan generic operations to count entries in observed.variants for which field available equals true. '
            'Return only JSON with an operations array, each item having operation, input, output, parameters. '
            'An input has binding and path (a list). Output has id and name; use unique IDs. '
            'Available operations are filter, count, select, sum, sort, compare, get_field. '
            'filter examines dictionary values, with parameters {"path":["available"],"equals":true}; '
            'count counts list or object elements and takes empty parameters. '
            'Use the output of one operation as the input of the next. No numeric answer is needed.\n' +
            json.dumps({'binding_id':'observed','binding_value':case['value']},ensure_ascii=False))
    reply=generate(model='openai/gpt-4.1-mini',messages=[UserMessage(role='user',content=prompt)],temperature=0,call_name='operation_selection_probe')
    result={'case_id':case['case_id'],'source':case['source'],'message_index':case['message_index'],'prompt':prompt,
            'model_output':reply.content,'usage':reply.usage,'cost':reply.cost,'latency':reply.generation_time_seconds}
    store=ExecutionBindings();store.create({'id':'observed','name':'visible result'});store.resolve('observed',case['value'],{'source':case['source']})
    expected=sum(v.get('available') is True for v in case['value']['variants'].values())
    try:
        plan=json.loads(extract_json_from_llm_response(reply.content or ''))['operations']
        if not isinstance(plan,list) or not 1 <= len(plan) <= 4: raise ValueError('invalid plan length')
        for step in plan:
            binding=derive(store,step['operation'],step['input'],step['output'],**step.get('parameters',{}))
        result.update({'plan':plan,'actual':binding.value,'expected':expected,'correct':type(binding.value) is int and binding.value==expected,'error':None})
    except (ValueError,TypeError,KeyError) as exc:
        result.update({'error':f'{type(exc).__name__}: {exc}','correct':False,'expected':expected})
    return result

def main():
    records=[]
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures=[pool.submit(run,case) for case in cases()]
        for f in as_completed(futures):
            try: records.append(f.result())
            except Exception as exc: records.append({'request_error':f'{type(exc).__name__}: {exc}'})
    out=Path('results/operation_selection_probe.jsonl')
    out.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in records),encoding='utf-8')
    print(json.dumps({'attempts':len(records),'correct':sum(r.get('correct',False) for r in records),
                      'errors':sum(bool(r.get('error') or r.get('request_error')) for r in records)},indent=2))
if __name__=='__main__': main()
