"""Run paired binding-selection experiments against an OpenAI-compatible endpoint."""
import argparse
import json
import os
from pathlib import Path
from agent.model_client import OpenAICompatibleClient
from agent.planner import Planner
from benchmark.binding_selection import CONDITIONS, render_scenario
from benchmark.evaluator import evaluate_selection, summarize
from benchmark.scenario_generator import generate_scenarios

def run(scenarios, model, conditions=CONDITIONS):
    planner = Planner(model)
    for scenario in scenarios:
        ids = [b['id'] for b in scenario['candidates']]
        for condition in conditions:
            prompt = render_scenario(scenario, condition)
            record = {'scenario': scenario, 'condition': condition, 'prompt': prompt}
            try:
                response = model.complete(prompt)
                record.update({'output': response.text, 'input_tokens': response.input_tokens, 'output_tokens': response.output_tokens, 'latency_seconds': response.latency_seconds})
                from agent.validator import validate_selection
                selected = validate_selection(json.loads(response.text)['selected_binding_ids'], ids)
                record['selected_ids'] = selected
                record['metrics'] = evaluate_selection(scenario['expected_ids'], selected, [b['id'] for b in scenario['candidates'] if b['validity'] != 'valid'])
            except Exception as exc:
                record['error'] = f'{type(exc).__name__}: {exc}'
            yield record

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base-url', default='http://localhost:11434/v1')
    p.add_argument('--model', required=True)
    p.add_argument('--count', type=int, default=50)
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--output', type=Path, default=Path('results/e01.jsonl'))
    p.add_argument('--conditions', nargs='+', choices=CONDITIONS, default=list(CONDITIONS))
    args = p.parse_args()
    model = OpenAICompatibleClient(args.base_url, args.model, os.environ.get('MODEL_API_KEY', ''))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    records = list(run(generate_scenarios(args.count, args.seed), model, args.conditions))
    with args.output.open('w', encoding='utf-8') as out:
        for record in records:
            out.write(json.dumps(record, ensure_ascii=False) + '\n')
    summary = {condition: summarize([r for r in records if r['condition'] == condition]) for condition in args.conditions}
    print(json.dumps(summary, indent=2))

if __name__ == '__main__':
    main()
