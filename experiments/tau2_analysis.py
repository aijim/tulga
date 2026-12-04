"""Generate evidence pointers for manual analysis of failed pilot trajectories."""
import argparse
import json
from pathlib import Path

def render(directory):
    lines = ['# Pilot failure evidence', '', 'These are diagnostic observations, not causal labels. Review the linked JSON trajectories and annotate binding correctness and context misses independently.', '']
    for path in sorted(directory.glob('*.json')):
        r = json.loads(path.read_text(encoding='utf-8'))
        if 'architecture' not in r:
            continue
        m = r.get('metrics', {})
        errors = sum('error' in s for s in r.get('state_snapshots', []))
        if r.get('error') or m.get('official_reward') != 1 or errors or m.get('invalid_tool_results', 0):
            sim = r.get('simulation', {})
            reward = sim.get('reward_info', {}) or {}
            unmatched = [a['action']['name'] for a in reward.get('action_checks', []) if not a.get('action_match')]
            lines.append(f"- [{r['architecture']} task {r['task_id']}]({path.name}): reward {m.get('official_reward', 'unavailable')}; termination {sim.get('termination_reason', 'unavailable')}; error tool results {m.get('invalid_tool_results', 'unknown')}; repeated call signatures {m.get('repeated_tool_calls', 'unknown')}; failed state updates {errors}; unmatched action checks {', '.join(unmatched) or 'none recorded'}" + (f"; run error {r['error']}" if r.get('error') else '') + '.')
    lines.extend(['', 'A repeated call may be appropriate after the world changes. An unmatched check does not by itself explain the overall reward. Error counts do not replace semantic review of state snapshots.', ''])
    return '\n'.join(lines)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path, nargs='?', default=Path('results/tau2_comparison'))
    print(render(p.parse_args().directory))
if __name__ == '__main__':
    main()
