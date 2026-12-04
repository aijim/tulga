"""Generate descriptive reports; never treat recorded action matching as unique correctness."""
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path
from diagnostics.symbolic.reference_experiment import equivalent_recorded_arguments

ROOT=Path('results/symbolic_selection')
CASES=Path('datasets/symbolic_selection/reference_cases.jsonl')

def avg(vals):return sum(vals)/len(vals) if vals and all(isinstance(x,(int,float)) for x in vals) else None
def display(x):return '—' if x is None else f'{x:.1f}'

def reference_summary(group):
    records=[json.loads(p.read_text()) for p in sorted((ROOT/'reference'/group).glob('*.json'))]
    groups={}
    names=('R1','R2','R3','R4','R5') if group=='policy' else ('S1','S2','S3','S4')
    for name in names:
        rs=[r for r in records if (r['policy'] if group=='policy' else r['metadata_level'])==name]
        entries=[r.get('evaluation',{}) for r in rs]
        refs=[x for e in entries for x in e.get('references',[])]
        valid=[x for x in refs if x.get('valid')]
        unamb=[r for r in rs if not r.get('parallel_reference_action')]
        groups[name]={'attempts':len(rs),'calls_with_refs':sum(bool(e.get('references')) for e in entries),
                      'reference_nodes':len(refs),'valid_reference_nodes':len(valid),
                      'valid_refs_matching_recorded_value':sum(x.get('matches_recorded_value') is True for x in valid),
                      'invalid_reference_nodes':sum(not x.get('valid') for x in refs),
                      'equivalent_to_recorded':sum(e.get('equivalent_to_recorded') is True for e in entries),
                      'nonparallel_equivalent':sum(r.get('evaluation',{}).get('equivalent_to_recorded') is True for r in unamb),
                      'nonparallel_cases':len(unamb),
                      'local_executed_without_error':sum(isinstance(e.get('local_transition'),dict) and not e['local_transition'].get('error') for e in entries),
                      'local_executed_but_different':sum(isinstance(e.get('local_transition'),dict) and not e['local_transition'].get('error') and e.get('equivalent_to_recorded') is False for e in entries),
                      'policy_rejected':sum(e.get('error')=='policy rejected' for e in entries),
                      'other_errors':sum(bool(r.get('error') or (r.get('evaluation',{}).get('error') and r['evaluation']['error']!='policy rejected')) for r in rs),
                      'mean_input_tokens':avg([(r.get('usage') or {}).get('prompt_tokens') for r in rs]),
                      'mean_output_tokens':avg([(r.get('usage') or {}).get('completion_tokens') for r in rs]),
                      'mean_latency_seconds':avg([r.get('latency') for r in rs])}
    return groups

def computation_summary():
    records=[json.loads(p.read_text()) for p in sorted((ROOT/'computation').glob('O*.json'))]
    result={}
    def has_product_source(record):
        for op in record.get('operations',[]):
            if op.get('decision',{}).get('input',{}).get('binding')=='product':
                return True
        for call in record.get('calls',[]):
            try: output=json.loads(call.get('output') or '')
            except (ValueError,TypeError): continue
            def visit(value):
                if isinstance(value,dict):
                    if '$ref' in value and isinstance(value['$ref'],dict) and value['$ref'].get('binding')=='product':return True
                    return any(visit(v) for v in value.values())
                if isinstance(value,list):return any(visit(v) for v in value)
                return False
            if visit(output):return True
        return False
    def correct_filter(record):
        for op in record.get('operations',[]):
            name=op.get('operation') or op.get('decision',{}).get('operation')
            params=op.get('parameters',op.get('decision',{}).get('parameters',{}))
            if name=='filter' and params.get('path')==['available'] and params.get('equals') is True and 'error' not in op:return True
        return False
    for mode in ('O1','O2','O3','O4'):
        rs=[r for r in records if r['mode']==mode]; ops=[o for r in rs for o in r.get('operations',[])]
        def op_name(o):return o.get('operation') or o.get('decision',{}).get('operation')
        result[mode]={'trials':len(rs),'selected_computation':sum(r.get('computation_selected',False) for r in rs),
                      'product_source_selected':sum(has_product_source(r) for r in rs),
                      'correct_filter_executed':sum(correct_filter(r) for r in rs),
                      'count_attempted':sum(any(op_name(o)=='count' for o in r.get('operations',[])) for r in rs),
                      'correct_runtime_numeric_result':sum(r.get('computed_result_matches') is True for r in rs),
                      'correct_final_numeric_match':sum(r.get('answer_numeric_match') is True for r in rs),
                      'operation_errors':sum(bool(o.get('error')) for o in ops),'run_errors':sum(bool(r.get('error')) for r in rs),
                      'mean_operation_count':avg([len(r.get('operations',[])) for r in rs]),
                      'mean_calls':avg([len(r.get('calls',[])) for r in rs]),
                      'mean_input_tokens':avg([sum((c.get('usage') or {}).get('prompt_tokens',0) for c in r.get('calls',[])) for r in rs]),
                      'mean_output_tokens':avg([sum((c.get('usage') or {}).get('completion_tokens',0) for c in r.get('calls',[])) for r in rs]),
                      'mean_latency_seconds':avg([r.get('elapsed_seconds') for r in rs])}
    return result

def context_summary():
    rows=[json.loads(x) for x in (ROOT/'context_measurements.jsonl').read_text().splitlines() if x]
    return {name:{'cases':len(g),'mean_context_tokens':avg([x['context_tokens'] for x in g]),'mean_total_tokens':avg([x['estimated_total_tokens'] for x in g])}
            for name in sorted({r['representation'] for r in rows}) for g in [[r for r in rows if r['representation']==name]]}

def refund_summary():
    records=[json.loads(p.read_text()) for p in sorted((ROOT/'refund').glob('O*.json'))]
    result={}
    def source_bindings(record):
        found=set()
        def visit(value):
            if isinstance(value,dict):
                if isinstance(value.get('binding'),str):found.add(value['binding'])
                for child in value.values():visit(child)
            elif isinstance(value,list):
                for child in value:visit(child)
        for call in record.get('calls',[]):
            try:visit(json.loads(call.get('output') or ''))
            except (ValueError,TypeError):pass
        return found
    for mode in ('O1','O2','O3','O4'):
        rs=[r for r in records if r['mode']==mode]
        ops=[o for r in rs for o in r.get('operations',[])]
        def op_name(o):return o.get('operation') or o.get('decision',{}).get('operation')
        result[mode]={'trials':len(rs),'selected_computation':sum(r.get('computation_selected',False) for r in rs),
                      'all_source_bindings_referenced':sum({'order','keyboard','thermostat'} <= source_bindings(r) for r in rs),
                      'successful_compare':sum(any(op_name(o)=='compare' and 'error' not in o for o in r.get('operations',[])) for r in rs),
                      'refund_mention':sum(r.get('answer_mentions_refund') is True for r in rs),
                      'refund_amount_mention':sum(r.get('answer_mentions_refund') is True and str(abs(Decimal(r['expected_difference']))) in (r.get('final_answer') or '') for r in rs if r.get('expected_difference') is not None),
                      'run_errors':sum(bool(r.get('error')) for r in rs),'operation_errors':sum(bool(o.get('error')) for o in ops),
                      'mean_calls':avg([len(r.get('calls',[])) for r in rs]),
                      'mean_input_tokens':avg([sum((c.get('usage') or {}).get('prompt_tokens',0) for c in r.get('calls',[])) for r in rs]),
                      'mean_output_tokens':avg([sum((c.get('usage') or {}).get('completion_tokens',0) for c in r.get('calls',[])) for r in rs]),
                      'mean_latency_seconds':avg([r.get('elapsed_seconds') for r in rs])}
    return result

def render(data):
    lines=['# Symbolic action-selection diagnostics','','These are decision-level checks on ten correlated cases from five existing retail tasks, not official end-to-end scores. All labels based on a recorded action require independent review; an accepted alternative is not necessarily wrong. Two cases came from a parallel action turn and are especially ambiguous.','','## Reference policy','','| Policy | Calls with references | Valid / attempted reference nodes | Proposals equivalent to recorded | Nonparallel equivalents | Local calls accepted | Policy rejects | Mean input / output tokens | Mean model seconds |','| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for name,r in data['reference_policy'].items():
        lines.append(f"| {name} | {r['calls_with_refs']}/{r['attempts']} | {r['valid_reference_nodes']}/{r['reference_nodes']} | {r['equivalent_to_recorded']}/{r['attempts']} | {r['nonparallel_equivalent']}/{r['nonparallel_cases']} | {r['local_executed_without_error']}/{r['attempts']} | {r['policy_rejected']} | {display(r['mean_input_tokens'])} / {display(r['mean_output_tokens'])} | {display(r['mean_latency_seconds'])} |")
    lines.extend(['','R4 rejects a literal only when its exact value was first observed in a previous tool result and its argument field is identifier-shaped. It is a narrow deterministic enforcement rule, not a general origin or correctness classifier. R5 exposes all leaf paths and selected non-identifier attributes; it does not expose all values. Field/binding semantic correctness has no denominator when references are not selected and still requires independent annotation.','','## Semantic metadata under the same R3 policy','','| Variant | Calls with references | Proposals equivalent to recorded | Mean input / output tokens |','| --- | ---: | ---: | ---: |'])
    for name,r in data['metadata'].items():lines.append(f"| {name} | {r['calls_with_refs']}/{r['attempts']} | {r['equivalent_to_recorded']}/{r['attempts']} | {display(r['mean_input_tokens'])} / {display(r['mean_output_tokens'])} |")
    lines.extend(['','S2–S4 add descriptions, purpose and producer/source pointers derived from the same visible conversation and prior tool call; no hidden task answers are added. They can still make information easier to use, so this is an enrichment ablation, not proof of semantic equivalence.','','## Computation case 1: availability count','','Three trials per condition reuse the same observed product data and user question. These are repeated trials on one case, not three independent tasks. The expected count is computed from the observed boolean fields.','','| Mode | Computation selected | Product source selected | Correct filter executed | Count attempted | Correct runtime numeric result | Final answer numeric match | Operation errors | Mean operations | Mean calls | Mean input / output tokens | Mean total seconds |','| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |'])
    for name,r in data['computation'].items():lines.append(f"| {name} | {r['selected_computation']}/{r['trials']} | {r['product_source_selected']}/{r['trials']} | {r['correct_filter_executed']}/{r['trials']} | {r['count_attempted']}/{r['trials']} | {r['correct_runtime_numeric_result']}/{r['trials']} | {r['correct_final_numeric_match']}/{r['trials']} | {r['operation_errors']} | {display(r['mean_operation_count'])} | {display(r['mean_calls'])} | {display(r['mean_input_tokens'])} / {display(r['mean_output_tokens'])} | {display(r['mean_latency_seconds'])} |")
    lines.extend(['','A numeric match checks only the number in the final response; independent review is needed for the whole answer. O3 requires at least one successful operation, not necessarily a successful count. O4 requires an expression, so selecting a computation there is enforced rather than autonomous. Correct-source and filter checks are saved in summary.json.','','## Computation case 2: exchange price comparison','','The user asks whether the selected exchange requires payment or yields a refund. The visible prices imply a $16.63 refund. Three trials per mode again represent one case, not independent tasks. Refund and amount mentions are narrow text checks, not complete answer adjudication.','','| Mode | Computation selected | All source bindings referenced | Successful compare | Refund mentioned | Refund and 16.63 mentioned | Run errors | Mean calls | Mean input / output tokens | Mean total seconds |','| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |'])
    for name,r in data['refund'].items():lines.append(f"| {name} | {r['selected_computation']}/{r['trials']} | {r['all_source_bindings_referenced']}/{r['trials']} | {r['successful_compare']}/{r['trials']} | {r['refund_mention']}/{r['trials']} | {r['refund_amount_mention']}/{r['trials']} | {r['run_errors']} | {display(r['mean_calls'])} | {display(r['mean_input_tokens'])} / {display(r['mean_output_tokens'])} | {display(r['mean_latency_seconds'])} |")
    lines.extend(['','O4 is forced to express a computation; an invalid expression cannot be treated as a wrong arithmetic result because it may not execute. The single-criterion refund heuristic and the expression semantics require independent review.','','## Context serialization estimates','','| Representation | Mean context tokens | Mean total tokens with policy and tool schema |','| --- | ---: | ---: |'])
    for name,r in data['context'].items():lines.append(f"| {name} | {display(r['mean_context_tokens'])} | {display(r['mean_total_tokens'])} |")
    lines.extend(['','These are local o200k_base tokenizer estimates, not billed tokens, and no decision quality was tested in this serializer-only comparison. The flattened directory repeats paths for list elements, so it can exceed the full-value representation. Archive retrieval is implemented as an explicit local observation lookup but not as an agent-accessible C6 decision condition.','','The raw case dataset and records contain complete visible prefixes, prompts, outputs, usage, paths, enforcement decisions and local tool responses. No ground-truth argument is supplied to model prompts; dataset labels retain the recorded future action solely for deterministic retrospective comparison. All cases remain pending independent review.',''])
    return '\n'.join(lines)

def main():
    data={'reference_policy':reference_summary('policy'),'metadata':reference_summary('metadata'),'computation':computation_summary(),'refund':refund_summary(),'context':context_summary()}
    (ROOT/'summary.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    text=render(data);Path('SYMBOLIC_SELECTION_RESULTS.md').write_text(text,encoding='utf-8');print(text)
if __name__=='__main__':main()
