"""Small demand-driven access probes using the existing synthetic reference fixture."""
import argparse
import json
import os
from pathlib import Path
from copy import deepcopy
from openpyxl import load_workbook
from adapters.workplace.browser_backend import CombinedBackend
from adapters.workplace.table_processing import TableProcessingBackend
from agent.model_client import OpenAIResponsesClient
from experiments.live_reference_only_probe import ScopedInspector
from runtime.unified.reactive_mapping import map_input as default_input_mapper
from experiments.live_reference_transfer_probe import MODEL, TABLE, EXPECTED, SpreadsheetFixture, SeedThenModel, guarded_module
from tulga import TulgaAgent

TASKS = {
    'transfer': 'Write the provided table as a spreadsheet at /workspace/report.xlsx.',
    'structure': 'What are the column names of the provided table?',
    'specific': 'How many attendance days are recorded for Team 09 in the provided table?',
    'total': 'What is the exact sum of attendance days in the provided table?',
    'interpret': 'Describe how attendance days change as the team number increases in the provided table.',
}


def metadata_only(request, invocation_id):
    prompt, tools, context = default_input_mapper(request, invocation_id)
    for index, binding in enumerate(prompt.get('bindings', [])):
        if binding.get('id') not in ('task:table', 'task:action_1') or 'value' not in binding:
            continue
        value = binding['value']
        view = {k: deepcopy(v) for k, v in binding.items() if k not in ('value', 'view', 'complete')}
        view.update(view='metadata', complete=False, notice='Full value omitted; inspect this binding using an authorized operation if needed.')
        if binding['id'] == 'task:table':
            view.update(description='Source table', schema=deepcopy(value['schema']), row_count=len(value['rows']))
        else:
            rows = json.loads(value)
            view.update(description='Serialized spreadsheet rows', produced_by='table_to_rows', data_rows=len(rows)-1, columns=rows[0])
        prompt['bindings'][index] = view
    if any(b.get('id') == 'task:action_1' for b in prompt.get('bindings', [])) and len(prompt.get('history', [])) == 1:
        serialized = json.dumps({'prompt': prompt, 'tools': tools}, ensure_ascii=False)
        # Team 09 is itself stated in one question, not a leaked data row.
        if any(row['department'] in serialized for row in TABLE['rows'] if row['department'] != 'Team 09'):
            raise ValueError('initial model context leaks row data')
    return prompt, tools, context


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--task', required=True, choices=TASKS)
    p.add_argument('--output', required=True)
    p.add_argument('--offline', action='store_true')
    args = p.parse_args()
    out = Path(args.output)
    if out.exists():
        raise ValueError('refusing to overwrite prior evidence')
    out.mkdir(parents=True, mode=0o700)
    os.chmod(out, 0o700)
    guard = guarded_module()
    ledger = guard.BudgetLedger(out/'ledger.json', 0.5, 0.5, 'demand-'+args.task)
    recorder = guard.InferenceRecorder(out/'provider_inferences.json', ledger, 'demand-'+args.task, 'native-reactive')
    client = None
    if not args.offline:
        client = OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL', 'https://api.openai.com/v1'), MODEL, os.environ['OPENAI_API_KEY'], reasoning_effort='medium', timeout=120)
        create = client._client.responses.create
        def bounded(**body):
            body['max_output_tokens'] = 1024
            return create(**body)
        client._client.responses.create = bounded
    model = SeedThenModel(client, recorder, guard, args.offline)
    writer = SpreadsheetFixture(out)
    agent = TulgaAgent(model, CombinedBackend(TableProcessingBackend(), writer, ScopedInspector()), artifact_root=out/'objects', artifact_threshold=1, reactive_interface='native', reactive_input_mapper=metadata_only, inference_record_dir=out/'guard_journal')
    record = {'task': args.task, 'goal': TASKS[args.task], 'fixture': '17 synthetic rows', 'first_decision': 'scripted table_to_rows', 'model': MODEL, 'kind': 'offline-fixture' if args.offline else 'live'}
    try:
        task = agent.submit(TASKS[args.task], task_id='task', inputs={'table': TABLE}, budget=4)
        agent.advance(max_steps=1, snapshot=out/'runtime.snapshot.json')
        runtime = agent._controller.runtime
        assert runtime.retrieve_binding(task, 'task:action_1').value == EXPECTED
        agent.advance(max_steps=3, snapshot=out/'runtime.snapshot.json')
        state = runtime.agent_state['__flat_reactive__'][task]
        record['runtime'] = agent.inspect(task)['status']
        record['model_calls'] = model.live_calls
        record['decisions'] = [{'name': c.get('name'), 'arguments': c.get('arguments')} for t in state['traces'][1:] for c in t.get('tool_calls', [])]
        record['errors'] = [h['error'] for h in state['history'] if 'error' in h]
        record['exact_hydration'] = writer.received[0] == EXPECTED if writer.received else None
        if (out/'report.xlsx').exists():
            with (out/'report.xlsx').open('rb') as stream:
                book = load_workbook(stream, data_only=False)
                record['workbook_exact'] = list(book.active.values) == [tuple(row) for row in json.loads(EXPECTED)]
                book.close()
    except Exception as exc:
        record['error_type'] = type(exc).__name__
    finally:
        guard._atomic_json(out/'result.json', record)
        os.chmod(out/'result.json', 0o600)
    print(json.dumps({k: record.get(k) for k in ('task', 'kind', 'runtime', 'model_calls', 'decisions', 'exact_hydration', 'workbook_exact', 'error_type')}))

if __name__ == '__main__':
    main()
