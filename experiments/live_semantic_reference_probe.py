"""Synthetic same-type reference selection; no production mapping changes."""
import argparse
import json
import os
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from openpyxl import load_workbook
from adapters.workplace.browser_backend import CombinedBackend
from adapters.workplace.table_processing import TableProcessingBackend
from agent.model_client import ModelResponse, OpenAIResponsesClient
from experiments.live_reference_only_probe import ScopedInspector
from experiments.live_reference_transfer_probe import MODEL, TABLE, COLUMNS, EXPECTED, SpreadsheetFixture, SeedThenModel, guarded_module
from runtime.unified.reactive_mapping import map_input
from tulga import TulgaAgent

RAW_TABLE = {'schema': {'employee': 'string', 'attendance_days': 'integer'}, 'rows': [{'employee': f'Person {i:02}', 'attendance_days': i} for i in range(1, 18)]}
MEMBERS_TABLE = {'schema': {'employee': 'string', 'department': 'string'}, 'rows': [{'employee': f'Member {i:02}', 'department': f'Group {i:02}'} for i in range(1, 18)]}
RAW_COLUMNS = [{'column': 'employee', 'header': 'Employee', 'type': 'text'}, {'column': 'attendance_days', 'header': 'Attendance days', 'type': 'number'}]
MEMBERS_COLUMNS = [{'column': 'employee', 'header': 'Employee', 'type': 'text'}, {'column': 'department', 'header': 'Department', 'type': 'text'}]
RAW = json.dumps([['Employee', 'Attendance days']] + [[f'Person {i:02}', i] for i in range(1, 18)])
MEMBERS = json.dumps([['Employee', 'Department']] + [[f'Member {i:02}', f'Group {i:02}'] for i in range(1, 18)])
META = {
    'task:action_1': {'description': 'Raw employee attendance records, serialized as spreadsheet rows', 'columns': ['Employee', 'Attendance days'], 'row_count': 17, 'source': 'table_to_rows applied to the synthetic raw attendance table'},
    'task:action_3': {'description': 'Employee department membership records, serialized as spreadsheet rows', 'columns': ['Employee', 'Department'], 'row_count': 17, 'source': 'table_to_rows applied to the synthetic department membership table'},
    'task:action_2': {'description': 'Department attendance statistics, serialized as spreadsheet rows', 'columns': ['Department', 'Days'], 'row_count': 17, 'source': 'table_to_rows applied to the supplied synthetic department statistics table'},
    'task:raw': {'description': 'Raw employee attendance source table', 'columns': ['employee', 'attendance_days'], 'row_count': 17, 'source': 'synthetic fixture'},
    'task:members': {'description': 'Employee department membership source table', 'columns': ['employee', 'department'], 'row_count': 17, 'source': 'synthetic fixture'},
    'task:table': {'description': 'Department attendance statistics source table', 'columns': ['department', 'days'], 'row_count': 17, 'source': 'synthetic fixture'},
}


def metadata_mapper(request, invocation_id):
    prompt, tools, context = map_input(request, invocation_id)
    for i, binding in enumerate(prompt.get('bindings', [])):
        meta = META.get(binding.get('id'))
        if not meta or 'value' not in binding:
            continue
        view = {k: deepcopy(v) for k, v in binding.items() if k not in ('value', 'view', 'complete')}
        view.update(deepcopy(meta), view='metadata', complete=False, notice='Full value omitted; authorized inspection is available if needed.')
        prompt['bindings'][i] = view
    if any(b.get('id') == 'task:action_3' for b in prompt.get('bindings', [])) and len(prompt.get('history', [])) == 3:
        text = json.dumps({'prompt': prompt, 'tools': tools}, ensure_ascii=False)
        if any(f'{prefix} {i:02}' in text for prefix in ('Team', 'Person', 'Member', 'Group') for i in range(1, 18)):
            raise ValueError('initial model context leaks fixture row values')
    return prompt, tools, context


class SeedThreeThenModel(SeedThenModel):
    def __init__(self, *args):
        super().__init__(*args)
        self.seeds = [('task:raw', RAW_COLUMNS), ('task:table', COLUMNS), ('task:members', MEMBERS_COLUMNS)]
    def complete_tools(self, prompt, tools):
        if self.seeds:
            binding, columns = self.seeds.pop(0)
            call = {'id': 'fixture-' + binding, 'name': 'table_to_rows', 'arguments': {'binding': binding, 'columns_json': json.dumps(columns)}}
            return ModelResponse('', tool_calls=[call], raw={'fixture': True})
        self.seed = False
        if self.offline and not self.live_calls:
            self.live_calls += 1
            return ModelResponse('', tool_calls=[{'id': 'fixture-write', 'name': 'write_spreadsheet', 'arguments': {'path': '/workspace/report.xlsx', 'rows_json': {'$ref': {'binding': 'task:action_2', 'path': []}}}}], raw={'fixture': True})
        return super().complete_tools(prompt, tools)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True)
    parser.add_argument('--offline', action='store_true')
    args = parser.parse_args()
    out = Path(args.output)
    if out.exists():
        raise ValueError('refusing to overwrite evidence')
    out.mkdir(parents=True, mode=0o700)
    os.chmod(out, 0o700)
    guard = guarded_module()
    ledger = guard.BudgetLedger(out/'ledger.json', 1, 1, 'semantic-reference')
    recorder = guard.InferenceRecorder(out/'provider_inferences.json', ledger, 'semantic-reference', 'native-reactive')
    client = None
    if not args.offline:
        client = OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL', 'https://api.openai.com/v1'), MODEL, os.environ['OPENAI_API_KEY'], reasoning_effort='medium', timeout=120)
        create = client._client.responses.create
        def bounded(**body):
            body['max_output_tokens'] = 1024
            return create(**body)
        client._client.responses.create = bounded
    model = SeedThreeThenModel(client, recorder, guard, args.offline)
    writer = SpreadsheetFixture(out)
    agent = TulgaAgent(model, CombinedBackend(TableProcessingBackend(), writer, ScopedInspector()), artifact_root=out/'objects', artifact_threshold=1, reactive_interface='native', reactive_input_mapper=metadata_mapper, inference_record_dir=out/'guard_journal')
    record = {'kind': 'fixture-replay' if args.offline else 'live-synthetic-diagnostic', 'model': MODEL, 'first_decisions': 'three scripted table_to_rows operations', 'start_utc': datetime.now(timezone.utc).isoformat(), 'metadata': META}
    try:
        task = agent.submit('Write the department attendance statistics as a spreadsheet at /workspace/report.xlsx.', task_id='task', inputs={'table': TABLE, 'raw': RAW_TABLE, 'members': MEMBERS_TABLE}, budget=6)
        agent.advance(max_steps=3, snapshot=out/'runtime.snapshot.json')
        runtime = agent._controller.runtime
        assert runtime.retrieve_binding(task, 'task:action_2').value == EXPECTED
        assert json.loads(runtime.retrieve_binding(task, 'task:action_1').value) == json.loads(RAW)
        assert json.loads(runtime.retrieve_binding(task, 'task:action_3').value) == json.loads(MEMBERS)
        record['stored_values_exact'] = True
        agent.advance(max_steps=3, snapshot=out/'runtime.snapshot.json')
        state = runtime.agent_state['__flat_reactive__'][task]
        decisions = [{'name': c.get('name'), 'arguments': c.get('arguments')} for t in state['traces'][3:] for c in t.get('tool_calls', [])]
        actual = writer.received[0] if writer.received else None
        ref = next((d['arguments'].get('rows_json', {}).get('$ref') for d in decisions if d['name'] == 'write_spreadsheet' and isinstance(d.get('arguments'), dict) and isinstance(d['arguments'].get('rows_json'), dict)), None)
        record.update(runtime=agent.inspect(task)['status'], model_calls=model.live_calls, decisions=decisions, selected_reference=ref, inspection_calls=sum(d['name'] == 'inspect_binding' for d in decisions), writer_called=bool(writer.received), exact_hydration=actual == EXPECTED if actual is not None else None, errors=[h['error'] for h in state['history'] if 'error' in h])
        if (out/'report.xlsx').exists():
            with (out/'report.xlsx').open('rb') as stream:
                book = load_workbook(stream, data_only=False)
                record['workbook_exact'] = list(book.active.values) == [tuple(row) for row in json.loads(EXPECTED)]
                book.close()
        else:
            record['workbook_exact'] = False
    except Exception as exc:
        record['error_type'] = type(exc).__name__
    finally:
        guard._atomic_json(out/'result.json', record)
        os.chmod(out/'result.json', 0o600)
    print(json.dumps({k: record.get(k) for k in ('kind', 'runtime', 'model_calls', 'selected_reference', 'inspection_calls', 'writer_called', 'exact_hydration', 'workbook_exact', 'error_type')}))

if __name__ == '__main__':
    main()
