"""Measure context serialization without making claims about decision quality."""
import json
from pathlib import Path
import tiktoken
from tau2.runner import build_environment
from diagnostics.symbolic.serializers import serialize_binding, structural_paths, retrieve_observation
from diagnostics.symbolic.pin import verify_benchmark_revision

CASES=Path('datasets/symbolic_selection/reference_cases.jsonl')
OUT=Path('results/symbolic_selection/context_measurements.jsonl')

def contexts(case):
    prefix=case['observed_prefix'];last_user=max((i for i,m in enumerate(prefix) if m.get('role')=='user'),default=0);recent=prefix[last_user:]
    plain=[serialize_binding(b,'complete','S1') for b in case['bindings']]
    directory=[serialize_binding(b,'directory','S1') for b in case['bindings']]
    projection=[serialize_binding(b,'projection','S1',structural_paths(b)) for b in case['bindings']]
    source_refs=[serialize_binding(b,'provenance','S4') for b in case['bindings']]
    legacy=[dict(b,raw_observation=retrieve_observation(case,b['id']).get('content')) for b in source_refs]
    return {'C1_history':{'history':prefix},
            'C2_history_values':{'history':prefix,'bindings':plain},
            'C3_recent_values':{'history':recent,'bindings':plain},
            'C4_recent_directory':{'history':recent,'bindings':directory},
            'C5_recent_projection':{'history':recent,'bindings':projection},
            'legacy_history_values_raw_provenance':{'history':prefix,'bindings':legacy},
            'recent_values_source_references':{'history':recent,'bindings':source_refs}}

def main():
    verify_benchmark_revision()
    enc=tiktoken.encoding_for_model('gpt-4.1-mini');env=build_environment('retail')
    rows=[]
    for line in CASES.read_text().splitlines():
        case=json.loads(line);tool=next(t for t in env.get_tools() if t.name==case['tool_name'])
        for name,context in contexts(case).items():
            body=json.dumps(context,ensure_ascii=False,sort_keys=True)
            full=json.dumps({'policy':env.get_policy(),'tool_schema':tool.openai_schema,'context':context},ensure_ascii=False,sort_keys=True)
            rows.append({'case_id':case['case_id'],'representation':name,'context_tokens':len(enc.encode(body)),
                         'estimated_total_tokens':len(enc.encode(full)),'encoding':enc.name,'context_characters':len(body),
                         'limitations':'Local tokenizer estimate; no model decision; policy and tool schema included in total.'})
    OUT.parent.mkdir(parents=True,exist_ok=True)
    OUT.write_text(''.join(json.dumps(r)+'\n' for r in rows),encoding='utf-8')
    for name in sorted({r['representation'] for r in rows}):
        x=[r for r in rows if r['representation']==name]
        print(name,round(sum(r['context_tokens'] for r in x)/len(x),1),round(sum(r['estimated_total_tokens'] for r in x)/len(x),1))
if __name__=='__main__':main()
