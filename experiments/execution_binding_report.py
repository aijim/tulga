"""Report the four execution-binding ablations without filling unknown annotations."""
import json
from collections import Counter
from pathlib import Path

ROOT = Path('results/execution_binding_pilot')
CONDITIONS = ('B1', 'B2', 'B3', 'B4')

def ratio(values):
    return f'{sum(v == 1 for v in values)}/{len(values)}' if values else '—'

def mean(values):
    return f'{sum(values) / len(values):.1f}' if values else '—'

def report():
    grouped = {c: [] for c in CONDITIONS}
    for p in sorted(ROOT.glob('B[1-4]_*.json')):
        r = json.loads(p.read_text())
        grouped[r['condition']].append((p, r))
    rows = []
    def cells(key, fn=mean):
        return [fn([r['metrics'][key] for _, r in grouped[c] if r.get('metrics') and r['metrics'].get(key) is not None]) for c in CONDITIONS]
    rows.append(('Completed / attempted', [f"{sum(bool(r.get('metrics')) for _, r in grouped[c])}/{len(grouped[c])}" for c in CONDITIONS]))
    rows.append(('Official reward 1', cells('official_reward', ratio)))
    for component in ('DB', 'NL_ASSERTION'):
        rows.append((f'{component} passed / evaluated', [ratio([r['metrics']['reward_breakdown'][component] for _, r in grouped[c] if r.get('metrics') and isinstance(r['metrics'].get('reward_breakdown'), dict) and component in r['metrics']['reward_breakdown']]) for c in CONDITIONS]))
    for name,key in [('Agent input tokens / task','input_tokens'),('Agent output tokens / task','output_tokens'),('User input tokens / task','user_input_tokens'),('User output tokens / task','user_output_tokens'),('Planning calls / task','planning_calls'),('State-update calls / task','state_update_calls'),('Internal operations / task','internal_operations'),('Execution steps / task','execution_steps_including_internal'),('Tool errors / task','invalid_tool_results'),('Reference resolution failures / task','reference_resolution_failures'),('Simulation seconds / task','latency_seconds')]:
        rows.append((name,cells(key)))
    for name,key in [('Estimated agent USD / task','agent_cost'),('Estimated user USD / task','user_cost')]:
        rows.append((name,cells(key, lambda vals: f'{sum(vals) / len(vals):.4f}' if vals else '—')))
    cost_success = []
    for c in CONDITIONS:
        ms = [r['metrics'] for _, r in grouped[c] if r.get('metrics')]
        successes = sum(m.get('official_reward') == 1 for m in ms)
        known = all(m.get('agent_cost') is not None and m.get('user_cost') is not None for m in ms)
        cost_success.append(f"{sum(m['agent_cost'] + m['user_cost'] for m in ms) / successes:.4f}" if successes and known else '—')
    rows.append(('Estimated agent + user USD / success', cost_success))
    for label,key in [('Native tool calls','native_tool_calls'),('Declared output bindings','declared_output_bindings'),('Successful direct outputs bound','successful_tool_outputs_bound'),('Exact direct outputs preserved','exact_tool_outputs_preserved'),('Reference arguments','reference_arguments'),('Reference calls with tool error','reference_calls_with_tool_error'),('Literal-only calls with tool error','literal_calls_with_tool_error')]:
        rows.append((label,[str(sum(r['metrics'][key] for _,r in grouped[c] if r.get('metrics') and r['metrics'].get(key) is not None)) if any(r.get('metrics') and r['metrics'].get(key) is not None for _,r in grouped[c]) else '—' for c in CONDITIONS]))
    lines = ['# Execution-binding pilot', '', '| Metric | B1 replacement | B2 direct | B3 references | B4 operations |', '| --- | ---: | ---: | ---: | ---: |']
    for label,values in rows: lines.append('| ' + label + ' | ' + ' | '.join(values) + ' |')
    lines.extend(['', 'Counts are from one run on each of five tasks. DB and NL denominators exclude runs where the official evaluator did not return that component. Exact preservation means the complete decoded tool return matched the stored value, not that the planner chose the right information. Incorrect literals and semantically wrong but valid references require independent annotation and are unknown. Rejected tool calls do not by themselves identify the defective argument.', '', 'B1 uses the existing native tool-calling/state-replacement agent; B2–B4 use a different JSON planner with full history plus state and single native calls. Consequently B1 vs B2 is confounded. B2 vs B3 and B3 vs B4 remain small, non-deterministic pilot comparisons; mechanism-use counts must be inspected before interpreting them. Internal operations consume simulator steps in B4. No evaluator cost is included in these rows.', ''])
    reference_file = Path('results/reference_selection_probe.jsonl')
    operation_file = Path('results/operation_selection_probe.jsonl')
    if reference_file.exists() and operation_file.exists():
        ref = [json.loads(x) for x in reference_file.read_text().splitlines() if x]
        ops = [json.loads(x) for x in operation_file.read_text().splitlines() if x]
        lines.extend(['## Separate saved-output probes', '',
                      f"The directly prompted reference probe resolved the expected value in {sum(r.get('value_correct', False) for r in ref)}/{len(ref)} attempts. The prompted operation probe produced the correct dynamic count in {sum(r.get('correct', False) for r in ops)}/{len(ops)} attempts.",
                      'These are narrow, repeated-field diagnostics on observed tool outputs, not official task scores. The operation prompt explicitly describes the filter and count sequence, so this is not evidence of autonomous operation selection. Raw inputs, responses, and usage are saved in the corresponding JSONL files.', ''])
    return '\n'.join(lines), grouped

def failure_evidence(grouped):
    lines = ['# Execution-binding pilot: failure evidence', '', 'These observations do not prove causal mechanisms. Consult each raw record for state changes, model decisions, original references, resolved arguments and official evaluator output.', '']
    for c in CONDITIONS:
        for path, r in grouped[c]:
            m = r.get('metrics')
            if not m:
                lines.append(f"- [{c} task {r['task_id']}]({path.name}): run error {r.get('error', 'unknown')}.")
            elif m['official_reward'] != 1 or m['invalid_tool_results'] or m['reference_resolution_failures'] or m['action_validation_errors']:
                lines.append(f"- [{c} task {r['task_id']}]({path.name}): official reward {m['official_reward']}; termination {r['simulation']['termination_reason']}; tool errors {m['invalid_tool_results']}; reference resolution failures {m['reference_resolution_failures']}; action validation errors {m['action_validation_errors']}; internal operations {m['internal_operations']}; official breakdown {m['reward_breakdown']}.")
    return '\n'.join(lines) + '\n'

def main():
    text,grouped=report()
    ROOT.mkdir(parents=True, exist_ok=True)
    (ROOT/'COMPARISON.md').write_text(text, encoding='utf-8')
    (ROOT/'FAILURE_EVIDENCE.md').write_text(failure_evidence(grouped), encoding='utf-8')
    print(text)
if __name__ == '__main__': main()
