"""Derive candidate action argument cases exclusively from visible trajectory prefixes."""
import json
from collections import defaultdict
from pathlib import Path
from diagnostics.symbolic.serializers import fields

ROOT = Path('datasets/symbolic_selection')

def clean(m):
    return {k:v for k,v in m.items() if k in {'role','content','tool_calls','id','error','requestor','execution_status'}}

def decode(m):
    try: return json.loads(m.get('content') or '')
    except (ValueError,TypeError): return m.get('content')

def observations(prefix):
    calls = {c['id']:c for m in prefix for c in m.get('tool_calls',[]) if c.get('id')}
    bindings=[]
    for i,m in enumerate(prefix):
        if m['role']!='tool' or m.get('error') or m.get('requestor','assistant')!='assistant': continue
        call=calls.get(m['id'])
        if not call: continue
        prior_users=[x.get('content','') for x in prefix[:i] if x['role']=='user']
        value=decode(m)
        bindings.append({'id':f'observation_{i:03d}','name':f"{call['name']}_result_{i}", 'data_type':'json', 'value':value,
                         'meaning':f"Observed return of {call['name']} with arguments {json.dumps(call.get('arguments',{}),sort_keys=True)}",
                         'intention':'Visible user request before acquisition: '+(prior_users[-1] if prior_users else ''),
                         'producer':call['name'],'provenance':{'message_index':i,'tool_call_id':m['id']}})
    return bindings

def scalar_args(value):
    if isinstance(value, dict):
        for v in value.values(): yield from scalar_args(v)
    elif isinstance(value, list):
        for v in value: yield from scalar_args(v)
    elif isinstance(value,(str,int,float,bool)) and value is not None: yield value

def data_values(bindings):
    return [(b['id'],path,v) for b in bindings for path,v in fields(b['value'])]

def build():
    ROOT.mkdir(parents=True,exist_ok=True)
    cases=[]
    for task in range(5):
        source=Path(f'results/tau2_comparison/history_{task}.json')
        r=json.loads(source.read_text());ms=r['simulation']['messages'];candidates=[]
        for i,m in enumerate(ms):
            if m['role']!='assistant': continue
            prefix=[clean(x) for x in ms[:i]]
            bs=observations(prefix)
            observed=[v for _,_,v in data_values(bs)]
            for call in m.get('tool_calls',[]):
                after=next((x for x in ms[i+1:] if x.get('role')=='tool' and x.get('id')==call.get('id')),None)
                if not after or after.get('error'):continue
                matching=sum(any(type(v) is type(x) and v==x for x in observed) for v in scalar_args(call['arguments']))
                if matching:
                    rank=0 if call['name'] in {'exchange_delivered_order_items','return_delivered_order_items','modify_pending_order_items'} else 1
                    candidates.append((rank,len(m.get('tool_calls',[])) > 1,-matching,-i,i,call,prefix,bs))
        candidates.sort(key=lambda x:x[:4])
        seen=set();chosen=[]
        for _,_,_,_,i,call,prefix,bs in candidates:
            key=call['name']
            if key in seen: continue
            seen.add(key);chosen.append((i,call,prefix,bs))
            if len(chosen)==2:break
        if len(chosen)<2: raise ValueError(f'not enough usable cases for {source}')
        for j,(i,call,prefix,bs) in enumerate(chosen):
            conversation=[]
            for m in prefix:
                if m['role']=='tool':
                    conversation.append({'role':'tool','id':m['id'],'content':'[tool result represented in binding store]','error':m.get('error',False)})
                else: conversation.append(m)
            cases.append({'case_id':f't{task}_case{j}','task_id':str(task),'source':str(source),'decision_message_index':i,
                          'tool_name':call['name'],'observed_prefix':prefix,'conversation':conversation,'bindings':bs,
                          'parallel_reference_action':len(ms[i].get('tool_calls',[]))>1,
                          'recorded_arguments':call['arguments'],'review_status':'pending_independent_review',
                          'label_note':'Recorded successful call is a reference observation, not proof that all alternatives are incorrect.'})
    path=ROOT/'reference_cases.jsonl'
    path.write_text(''.join(json.dumps(c,ensure_ascii=False)+'\n' for c in cases),encoding='utf-8')
    return cases
if __name__=='__main__':
    print('cases',len(build()))
