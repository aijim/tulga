"""Deterministic checks on observed structured tool returns from the saved pilot."""
import json
import re
from collections import Counter
from pathlib import Path
from tau2.data_model.message import ToolMessage
from runtime.execution_binding.store import ExecutionBindings
from runtime.execution_binding.tool_results import bind_tool_result
from runtime.execution_binding.references import resolve_reference
from runtime.execution_binding.operations import derive

ID = re.compile(r'^(?:#?W\d+|\d{8,}|(?:credit_card|gift_card|debit_card)_\d+)$')

def leaves(value, path=()):
    if isinstance(value, dict):
        for k, v in value.items():
            yield from leaves(v, path + (k,))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from leaves(v, path + (i,))
    elif isinstance(value, str) and ID.fullmatch(value):
        yield list(path), value

def main():
    stats = Counter()
    examples = []
    products = 0
    for path in sorted(Path('results/tau2_comparison').glob('*.json')):
        run = json.loads(path.read_text())
        for i, m in enumerate(run['simulation']['messages']):
            if m.get('role') != 'tool' or m.get('error'):
                continue
            try: payload = json.loads(m.get('content') or '')
            except (ValueError, TypeError): continue
            if not isinstance(payload, (dict, list)): continue
            store = ExecutionBindings()
            store.create({'id': 'observed', 'name': 'observed result'})
            bound = bind_tool_result(store, 'observed', ToolMessage.model_validate(m), {'source_trajectory': str(path), 'message_index': i})
            stats['structured_results'] += 1
            if bound.value == payload and bound.provenance[-1]['raw_observation'] == m['content']:
                stats['exact_results_preserved'] += 1
            for field_path, expected in leaves(payload):
                stats['identifier_references'] += 1
                actual = resolve_reference(store, {'binding': 'observed', 'path': field_path})
                if type(actual) is type(expected) and actual == expected:
                    stats['exact_identifiers_resolved'] += 1
                else:
                    examples.append({'file': str(path), 'message_index': i, 'path': field_path, 'expected': expected, 'actual': actual})
            if isinstance(payload, dict) and payload.get('name') == 'T-Shirt' and isinstance(payload.get('variants'), dict):
                products += 1
                derive(store, 'filter', {'binding': 'observed', 'path': ['variants']}, {'id': 'f', 'name': 'available'}, path=['available'], equals=True)
                count = derive(store, 'count', {'binding': 'f', 'path': []}, {'id': 'n', 'name': 'count', 'data_type': 'int'}).value
                if count == sum(v.get('available') is True for v in payload['variants'].values()): stats['correct_generic_counts'] += 1
    stats['tshirt_observations'] = products
    result = {'source': 'results/tau2_comparison', 'stats': dict(stats), 'mismatches': examples,
              'interpretation': 'Checks exact storage and explicit paths supplied by this deterministic test, not whether a model would select correct bindings or paths.'}
    out = Path('results/execution_binding_offline.json'); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))
if __name__ == '__main__': main()
