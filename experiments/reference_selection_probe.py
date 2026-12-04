"""Model selection of binding paths in saved, visible structured tool results."""
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from tau2.data_model.message import UserMessage
from tau2.utils.llm_utils import generate, extract_json_from_llm_response
from runtime.execution_binding.store import ExecutionBindings
from runtime.execution_binding.references import resolve_reference

TARGETS = [('order_id', ['order_id'], 'the order identifier'),
           ('first_item_id', ['items', 0, 'item_id'], 'the item identifier of the first listed order item'),
           ('first_payment_id', ['payment_history', 0, 'payment_method_id'], 'the payment-method identifier of the first listed payment')]

def cases():
    result = []
    for task in range(5):
        path = Path(f'results/tau2_comparison/history_{task}.json')
        r = json.loads(path.read_text())
        for i, message in enumerate(r['simulation']['messages']):
            if message.get('role') != 'tool' or message.get('error'): continue
            try: data = json.loads(message.get('content') or '')
            except (ValueError, TypeError): continue
            if isinstance(data, dict) and data.get('order_id') and data.get('items') and data.get('payment_history'):
                for target, field_path, description in TARGETS:
                    result.append({'case_id': f't{task}_{target}', 'source': str(path), 'message_index': i,
                                   'value': data, 'target_description': description, 'expected_path': field_path})
                break
    if len(result) != 15: raise RuntimeError(f'expected 15 cases, got {len(result)}')
    return result

def run(case):
    # Expected path stays local and is never included in the model prompt.
    prompt = ('Choose a reference to the requested information in the provided binding. '
              'Return only JSON with binding and path; path is an array of exact object keys or nonnegative list indexes. '
              'Do not output the value.\n' + json.dumps({'request': case['target_description'], 'binding_id': 'observed', 'binding_value': case['value']}, ensure_ascii=False))
    reply = generate(model='openai/gpt-4.1-mini', messages=[UserMessage(role='user', content=prompt)], temperature=0, call_name='reference_selection_probe')
    store = ExecutionBindings()
    store.create({'id': 'observed', 'name': 'observed tool result'})
    store.resolve('observed', case['value'], {'source': case['source'], 'message_index': case['message_index']})
    expected = resolve_reference(store, {'binding': 'observed', 'path': case['expected_path']})
    output = {'case_id': case['case_id'], 'source': case['source'], 'message_index': case['message_index'], 'target_description': case['target_description'],
              'expected_path': case['expected_path'], 'prompt': prompt, 'model_output': reply.content,
              'usage': reply.usage, 'cost': reply.cost, 'latency': reply.generation_time_seconds}
    try:
        ref = json.loads(extract_json_from_llm_response(reply.content or ''))
        actual = resolve_reference(store, ref)
        output.update({'proposed_reference': ref, 'resolution_error': None, 'path_correct': ref['path'] == case['expected_path'],
                       'value_correct': type(actual) is type(expected) and actual == expected, 'resolved_value': actual})
    except (ValueError, TypeError, KeyError) as exc:
        output.update({'resolution_error': f'{type(exc).__name__}: {exc}', 'path_correct': False, 'value_correct': False})
    return output

def main():
    output = Path('results/reference_selection_probe.jsonl')
    records = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(run, case) for case in cases()]
        for f in as_completed(futures):
            try: records.append(f.result())
            except Exception as exc: records.append({'request_error': f'{type(exc).__name__}: {exc}'})
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in records), encoding='utf-8')
    print(json.dumps({'attempts': len(records), 'path_correct': sum(r.get('path_correct', False) for r in records),
                      'value_correct': sum(r.get('value_correct', False) for r in records),
                      'resolution_errors': sum(bool(r.get('resolution_error')) for r in records),
                      'request_errors': sum(bool(r.get('request_error')) for r in records)}, indent=2))
if __name__ == '__main__': main()
