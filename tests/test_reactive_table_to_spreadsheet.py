"""Public reactive transfer of a derived row string without model reconstruction."""
import json
from pathlib import Path

from openpyxl import Workbook, load_workbook
import pytest

from tulga.adapters.workplace.browser_backend import CombinedBackend
from tulga.adapters.workplace.table_processing import TableProcessingBackend
from tulga.runtime.unified.information import InformationResolver
from tests.test_hybrid_agent import FakeClient
from tulga import TulgaAgent


class SpreadsheetFixture:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.received = []

    def list_capabilities(self):
        return [{'name': 'write_spreadsheet', 'inputs': {'path': 'str', 'rows_json': 'str'},
                 'execution_type': 'external_mutation', 'description': 'Write a spreadsheet.'}]

    def validate(self, name, arguments):
        if name != 'write_spreadsheet' or set(arguments) != {'path', 'rows_json'} or arguments['path'] != '/workspace/report.xlsx':
            raise PermissionError('unauthorized destination')
        if not isinstance(arguments['rows_json'], str):
            raise ValueError('rows must be JSON text')
        return dict(arguments)

    def execute(self, name, arguments, execution_id):
        self.validate(name, arguments)
        self.received.append(arguments['rows_json'])
        workbook = Workbook(); sheet = workbook.active
        for row in json.loads(arguments['rows_json']): sheet.append(row)
        workbook.save(self.directory / 'report.xlsx'); workbook.close()
        return {'status': 'completed', 'value': {'path': arguments['path']}}


def test_reactive_table_output_transfers_exactly_through_reference_and_restore(tmp_path):
    table = {'schema': {'department': 'string', 'days': 'integer'},
             'rows': [{'department': 'A', 'days': 5}, {'department': 'B', 'days': 7}]}
    columns = [{'column': 'department', 'header': 'Department', 'type': 'text'},
               {'column': 'days', 'header': 'Days', 'type': 'number'}]
    first = {'kind': 'tool', 'name': 'table_to_rows',
             'arguments': {'binding': 'task:table', 'columns_json': json.dumps(columns)}}
    second = {'kind': 'tool', 'name': 'write_spreadsheet',
              'arguments': {'path': '/workspace/report.xlsx', 'rows_json': {'$ref': {'binding': 'task:action_1', 'path': []}}}}
    fixture = SpreadsheetFixture(tmp_path)
    agent = TulgaAgent(FakeClient([first]), CombinedBackend(TableProcessingBackend(), fixture),
                       artifact_root=tmp_path / 'objects', artifact_threshold=1)
    task = agent.submit('Write report', task_id='task', inputs={'table': table})
    assert next(a for a in agent._controller._skill_contracts() if a['name'] == 'table_to_rows')['output_type'] == 'str'
    assert next(a for a in agent._controller.runtime.build_context(task)['available_actions'] if a['name'] == 'table_to_rows')['output_type'] == 'str'
    agent.advance(max_steps=1)
    runtime = agent._controller.runtime
    binding = runtime.retrieve_binding(task, 'task:action_1')
    assert binding.data_type == 'str' and isinstance(binding.value, str)
    expected = json.dumps([['Department', 'Days'], ['A', 5], ['B', 7]], ensure_ascii=False)
    assert binding.value == expected
    resolver = InformationResolver(runtime)
    obj = resolver.state['objects'][binding.data_ref]
    assert obj['provenance'][0]['action'] == 'table_to_rows'
    auth = resolver.workspace_authorization()
    with pytest.raises(PermissionError):
        resolver.get_data(binding.data_ref, {**auth, 'principal': 'different-principal'})
    snapshot = tmp_path / 'state.json'; agent.save(snapshot)
    fixture = SpreadsheetFixture(tmp_path)
    restored = TulgaAgent.resume(snapshot, FakeClient([second, {'kind': 'respond', 'text': 'done'}]),
                                 CombinedBackend(TableProcessingBackend(), fixture))
    restored.advance()
    assert restored.inspect(task)['status'] == 'completed'
    assert fixture.received == [expected]
    with (tmp_path / 'report.xlsx').open('rb') as stream:
        workbook = load_workbook(stream, data_only=False)
        assert list(workbook.active.values) == [('Department', 'Days'), ('A', 5), ('B', 7)]
        workbook.close()
    events = restored._controller.runtime.agent_state['__flat_reactive__'][task]['history']
    assert not [entry for entry in events if 'error' in entry]
