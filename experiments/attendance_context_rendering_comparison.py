"""Compare reversible context renderings using saved attendance prompts only."""
import csv
import json
import socket
from copy import deepcopy
from pathlib import Path

socket.socket.connect=lambda *a,**kw: (_ for _ in ()).throw(OSError('offline'))
import tiktoken
from runtime.artifacts.views import binding_view

ROOT=Path('results/attendance_derived_fix_continuation_20261206/runs/hr-check-attendance-multiple-days-department-with-chat/R')
OUTPUT=Path('research/attendance_context_rendering_comparison.csv')
ENC=tiktoken.get_encoding('o200k_base')
TABLES={'workplace:action_9','workplace:action_10'}

def encoded(value):return json.dumps(value,ensure_ascii=False,separators=(',',':'),default=str)
def counts(value):
 text=encoded(value);return len(text.encode('utf-8')),len(ENC.encode(text,disallowed_special=()))

def deduplicate(original):
    result=deepcopy(original);bindings={b['id']:b for b in result.get('bindings',[]) if b.get('complete') is True and 'value' in b};removed=0
    for entry in result.get('history',[]):
        view=entry.get('result') if isinstance(entry,dict) else None
        if not isinstance(view,dict) or view.get('complete') is not True or 'value' not in view:continue
        binding=bindings.get(view.get('id'))
        if not binding or binding.get('version') != 1 or view['value']!=binding['value']:continue
        # A retained record with an explicit same-invocation alias and version.
        view['value_ref']={'binding':binding['id'],'version':binding.get('version')}
        del view['value'];removed+=1
    return result,removed

def expand_deduplicated(context):
    result=deepcopy(context);bindings={b['id']:b for b in result.get('bindings',[])}
    for entry in result.get('history',[]):
        view=entry.get('result') if isinstance(entry,dict) else None
        if not isinstance(view,dict) or 'value_ref' not in view:continue
        ref=view.pop('value_ref');binding=bindings[ref['binding']]
        if binding.get('version')!=ref['version'] or binding.get('complete') is not True:raise ValueError('invalid reconstruction reference')
        view['value']=deepcopy(binding['value'])
    return result

def project_tables(context):
    result=deepcopy(context);values={}
    for index,b in enumerate(result.get('bindings',[])):
        if b.get('id') not in TABLES or b.get('complete') is not True or 'value' not in b:continue
        values[b['id']]=deepcopy(b)
        base={k:v for k,v in b.items() if k not in ('view','size_bytes','complete')}
        projected=binding_view(base,'preview')
        result['bindings'][index]=projected
    return result,values

def restore_tables(context,values):
    result=deepcopy(context)
    for index,b in enumerate(result.get('bindings',[])):
        if b.get('id') in values:result['bindings'][index]=deepcopy(values[b['id']])
    return result

def main():
    records=json.loads((ROOT/'inferences.json').read_text());rows=[]
    for index,entry in enumerate(records):
        original=json.loads(entry['request_snapshot']['prompt']);b,removed=deduplicate(original)
        assert expand_deduplicated(b)==original
        c,values=project_tables(b);assert restore_tables(c,values)==b
        if values:assert any(a.get('name')=='inspect_binding' for a in original['available_actions'])
        a_bytes,a_tokens=counts(original);b_bytes,b_tokens=counts(b);c_bytes,c_tokens=counts(c)
        rows.append({'call':index,'provider_input_tokens':(entry.get('response_snapshot',{}).get('usage') or {}).get('input_tokens'),'full_bytes':a_bytes,'full_local_tokens':a_tokens,'dedup_bytes':b_bytes,'dedup_local_tokens':b_tokens,'projected_bytes':c_bytes,'projected_local_tokens':c_tokens,'payloads_deduplicated':removed,'projected_objects':len(values),'full_reconstructed':True})
    with OUTPUT.open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');writer.writeheader();writer.writerows(rows)
    for k in ('full_local_tokens','dedup_local_tokens','projected_local_tokens','full_bytes','dedup_bytes','projected_bytes','payloads_deduplicated','projected_objects'):
        print(k, sum(row[k] for row in rows))
    print('calls',len(rows),'all structural reconstructions matched')
if __name__=='__main__':main()
