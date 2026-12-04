"""Render a compact, descriptive pilot table from saved run records."""
import argparse
from pathlib import Path
from experiments.tau2_report import summarize

def render(directory):
    data = summarize(directory)
    modes = ['history', 'summary', 'ordinary', 'semantic']
    rows = [('Completed / attempted', None), ('Official reward', 'official_reward'), ('Agent input tokens / task', 'input_tokens'), ('Agent output tokens / task', 'output_tokens'), ('Agent LLM calls / task', 'agent_calls'), ('User LLM calls / task', 'user_calls'), ('User input tokens / task', 'user_input_tokens'), ('User output tokens / task', 'user_output_tokens'), ('Tool errors / task', 'invalid_tool_results'), ('Repeated tool-call signatures / task', 'repeated_tool_calls'), ('Simulation seconds / task', 'latency_seconds'), ('Agent + user $ / success', 'agent_and_user_cost_per_success')]
    lines = ['| Metric | Full history | Summary | Ordinary state | Semantic state |', '| --- | ---: | ---: | ---: | ---: |']
    for title, key in rows:
        cells = []
        for mode in modes:
            item = data.get(mode)
            if not item:
                cells.append('—')
            elif key is None:
                cells.append(f"{item['completed']} / {item['attempted']}")
            else:
                value = item.get(key)
                cells.append('—' if value is None else (f'{value:.4f}' if key == 'agent_and_user_cost_per_success' else f'{value:.2f}'))
        lines.append('| ' + title + ' | ' + ' | '.join(cells) + ' |')
    lines.append('\nFigures are descriptive; cost excludes any unreported evaluator cost. Repeated signatures are not necessarily redundant. Missing or errored runs are not scored as successful.')
    return '\n'.join(lines) + '\n'

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path, nargs='?', default=Path('results/tau2_comparison'))
    args = p.parse_args()
    print(render(args.directory))
if __name__ == '__main__':
    main()
