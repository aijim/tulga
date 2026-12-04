"""Summarize diagnostic model-judge assessments without calling them official scores."""
import json
from collections import Counter
from pathlib import Path
from experiments.state_sufficiency import MODES

def summarize(directory=Path('results/state_sufficiency')):
    results = [json.loads(p.read_text()) for p in sorted(directory.glob('t*_m*.json'))]
    report = {'cases_with_records': len(results), 'conditions': {}}
    for mode in MODES:
        entries = [r['decisions'][mode] for r in results if mode in r.get('decisions', {})]
        per = {'attempted': len(entries), 'decision_errors': sum('error' in e for e in entries), 'judge_errors': sum(bool(e.get('judge', {}).get('error')) for e in entries if 'error' not in e)}
        for metric in ('action_correctness', 'argument_correctness', 'information_sufficiency'):
            values = [e.get('judge', {}).get('assessment', {}).get(metric) for e in entries if isinstance(e.get('judge', {}).get('assessment'), dict)]
            per[metric] = dict(Counter(values))
        for key in ('prompt_tokens', 'completion_tokens'):
            vals = [(e.get('usage') or {}).get(key) for e in entries if 'error' not in e]
            per['mean_decision_' + key] = sum(vals) / len(vals) if vals and all(isinstance(v, (int, float)) for v in vals) else None
            state_vals = [(r.get('automatic_states', {}).get(mode, {}).get('usage') or {}).get(key)
                          for r in results if mode in r.get('decisions', {})] if mode.startswith('auto_') else []
            per['mean_state_' + key] = (sum(state_vals) / len(state_vals) if state_vals and all(isinstance(v, (int, float)) for v in state_vals)
                                       else (0 if not mode.startswith('auto_') else None))
        calls = [t for e in entries for t in e.get('transition', [])]
        per['local_tool_calls'] = len(calls)
        per['local_tool_errors'] = sum(bool(t.get('error')) for t in calls)
        report['conditions'][mode] = per
    comparisons = {}
    for mode in MODES[1:]:
        pairs = []
        for record in results:
            ds = record.get('decisions', {})
            left = ds.get('history', {}).get('judge', {}).get('assessment')
            right = ds.get(mode, {}).get('judge', {}).get('assessment')
            if isinstance(left, dict) and isinstance(right, dict):
                pairs.append((left, right))
        comparisons[mode] = {'paired_cases': len(pairs), 'history_only_correct': sum(a['action_correctness'] == 'correct' and b['action_correctness'] == 'incorrect' for a, b in pairs),
                             'condition_only_correct': sum(a['action_correctness'] == 'incorrect' and b['action_correctness'] == 'correct' for a, b in pairs),
                             'either_uncertain': sum(a['action_correctness'] == 'uncertain' or b['action_correctness'] == 'uncertain' for a, b in pairs)}
    report['paired_action_comparisons'] = comparisons
    all_calls = []
    for record in results:
        all_calls.extend(record.get('automatic_states', {}).values())
        for entry in record.get('decisions', {}).values():
            if 'usage' in entry:
                all_calls.append(entry)
            if 'usage' in entry.get('judge', {}):
                all_calls.append(entry['judge'])
    report['accounting'] = {'recorded_logical_calls': len(all_calls)}
    for key in ('prompt_tokens', 'completion_tokens'):
        vals = [(call.get('usage') or {}).get(key) for call in all_calls]
        report['accounting'][key] = sum(vals) if vals and all(isinstance(v, (int, float)) for v in vals) else None
    costs = [call.get('cost') for call in all_calls]
    report['accounting']['estimated_cost'] = sum(costs) if costs and all(isinstance(v, (int, float)) for v in costs) else None
    report['limitations'] = ('The same model provides decisions and non-independent provisional judgements; '
                             'tool execution checks do not establish policy correctness. '
                             'Corrected states are lossless transcriptions pending human review; '
                             'no results are official benchmark scores. State-construction tokens are reported separately in summary.json; judge tokens and any human review effort are not included in decision-token means.')
    return report

def markdown(report):
    lines = ['# State sufficiency: preliminary diagnostic', '', f"Cases with saved records: {report['cases_with_records']}. The per-condition attempted counts may be smaller while the runner is active.", '',
             '| Condition | Judged actions: correct / incorrect / uncertain | Judged arguments: correct / incorrect / uncertain | Judged sufficiency: correct / incorrect / uncertain | Decision input / output tokens | State input / output tokens | Local tool errors / calls |', '| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    def counts(d): return ' / '.join(str(d.get(k, 0)) for k in ('correct', 'incorrect', 'uncertain'))
    for mode, item in report['conditions'].items():
        tokens = '—' if item['mean_decision_prompt_tokens'] is None or item['mean_decision_completion_tokens'] is None else f"{item['mean_decision_prompt_tokens']:.0f} / {item['mean_decision_completion_tokens']:.0f}"
        state_tokens = '—' if item['mean_state_prompt_tokens'] is None or item['mean_state_completion_tokens'] is None else f"{item['mean_state_prompt_tokens']:.0f} / {item['mean_state_completion_tokens']:.0f}"
        lines.append(f"| {mode} | {counts(item['action_correctness'])} | {counts(item['argument_correctness'])} | {counts(item['information_sufficiency'])} | {tokens} | {state_tokens} | {item['local_tool_errors']} / {item['local_tool_calls']} |")
    a = report['accounting']
    lines.extend(['', f"Recorded logical calls, including state construction and judging: {a['recorded_logical_calls']}; input tokens: {a['prompt_tokens']}; output tokens: {a['completion_tokens']}; benchmark-estimated model cost (USD): {a['estimated_cost']}.", '', report['limitations'], '', 'Each saved case record contains state-construction calls, decision prompts and responses, local transition results, judge prompts, assessments, usage and cost estimates. Independent review and a purpose-built curated-state annotation are still required. See [diagnostic review](DIAGNOSTIC_REVIEW.md) for a concrete judge discrepancy.', ''])
    return '\n'.join(lines)

if __name__ == '__main__':
    report = summarize()
    Path('results/state_sufficiency/summary.json').write_text(json.dumps(report, indent=2))
    Path('STATE_SUFFICIENCY_RESULTS.md').write_text(markdown(report))
    print(markdown(report))
