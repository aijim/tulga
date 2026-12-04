"""Summarize completed pilot records without treating failures as successes."""
import argparse
import json
from pathlib import Path
from collections import defaultdict

def summarize(directory):
    groups = defaultdict(list)
    for path in sorted(directory.glob('*.json')):
        record = json.loads(path.read_text(encoding='utf-8'))
        if 'architecture' in record:
            groups[record['architecture']].append(record)
    result = {}
    for mode, records in sorted(groups.items()):
        metrics = [r['metrics'] for r in records if r.get('metrics')]
        summary = {'attempted': len(records), 'completed': len(metrics), 'errors': len(records) - len(metrics)}
        for key in ('official_reward', 'input_tokens', 'output_tokens', 'agent_calls', 'user_calls', 'user_input_tokens', 'user_output_tokens', 'invalid_tool_results', 'repeated_tool_calls', 'latency_seconds'):
            values = [m[key] for m in metrics if m.get(key) is not None]
            summary[key] = sum(values) / len(values) if values and len(values) == len(metrics) else None
        costs = [m['agent_cost'] + m['user_cost'] for m in metrics if m.get('agent_cost') is not None and m.get('user_cost') is not None]
        successes = sum(m.get('official_reward') == 1 for m in metrics)
        summary['agent_and_user_cost_per_success'] = sum(costs) / successes if successes and len(costs) == len(metrics) else None
        result[mode] = summary
    return result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, nargs='?', default=Path('results/tau2_pilot'))
    args = parser.parse_args()
    print(json.dumps(summarize(args.directory), indent=2))
if __name__ == '__main__':
    main()
