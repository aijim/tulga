import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from adapters.workplace.inspection import BindingInspectionBackend
from adapters.workplace.browser_backend import CombinedBackend
from experiments.live_reference_transfer_probe import TABLE, EXPECTED, SpreadsheetFixture
from experiments.live_reference_only_probe import ScopedInspector
from tests.test_hybrid_agent import FakeClient
from tulga import TulgaAgent


class StructuredInspectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.inspector = ScopedInspector()
        self.agent = TulgaAgent(FakeClient([]), CombinedBackend(self.inspector), artifact_root=Path(self.tmp.name)/'artifacts')
        self.task = self.agent.submit('inspect', task_id='task', inputs={'table': TABLE}, budget=2)
        self.inspector.activate_frame(self.task)

    def invoke(self, op, options, binding='task:table'):
        return self.inspector.execute('inspect_binding', {'binding': binding, 'operation': op, 'options': json.dumps(options)}, 'test')['value']

    def test_recorded_rows_call_uses_logical_table(self):
        rows = self.invoke('rows', {'limit': 17})
        self.assertEqual(rows['rows'], TABLE['rows'])
        self.assertTrue(rows['complete'])
        self.assertEqual(self.invoke('rows', {'path': ['rows'], 'limit': 2})['rows'], TABLE['rows'][:2])
        with self.assertRaisesRegex(ValueError, r'requires a list.*dict.*rows'):
            self.invoke('rows', {'path': [], 'limit': 17})
        with self.assertRaisesRegex(ValueError, r'path.*missing.*available root fields.*rows.*schema'):
            self.invoke('rows', {'path': ['missing']})

    def test_replay_aggregate_failure_and_correct_requests(self):
        with self.assertRaisesRegex(ValueError, r"unsupported options:.*column.*function.*field.*operation.*count, sum, min, max"):
            self.invoke('aggregate', {'column': 'days', 'function': 'sum'})
        filtered = self.invoke('filter', {'field': 'department', 'equals': 'Team 09'})
        self.assertEqual(filtered['rows'], [{'department': 'Team 09', 'days': 63}])
        self.assertEqual(self.invoke('aggregate', {'operation': 'sum', 'field': 'days'}), {'value': 1071})
        self.assertEqual(self.invoke('aggregate', {'path': ['rows'], 'operation': 'sum', 'field': 'days'}), {'value': 1071})
        with self.assertRaisesRegex(ValueError, 'filter requires field'):
            self.invoke('filter', {'equals': 'Team 09'})
        with self.assertRaisesRegex(ValueError, r'not found.*department.*days|not found.*days.*department'):
            self.invoke('filter', {'field': 'missing', 'equals': 1})
        with self.assertRaisesRegex(ValueError, 'aggregate requires operation'):
            self.invoke('aggregate', {})
        with self.assertRaisesRegex(ValueError, 'unknown inspection operation'):
            self.invoke('median', {})

    def test_full_scope_and_bound_remain_enforced(self):
        self.assertEqual(self.invoke('full', {})['value'], TABLE)
        r = self.agent._controller.runtime
        r.create_task('other', task_id='other')
        r.create_binding('other', {'id': 'other:private', 'name': 'private', 'data_type': 'str'})
        r.resolve_binding('other', 'other:private', 'x'*20000, {'source': 'test'})
        with self.assertRaises(PermissionError):
            self.invoke('full', {}, 'other:private')
        r.create_binding('task', {'id': 'task:big', 'name': 'big', 'data_type': 'str'})
        r.resolve_binding('task', 'task:big', 'x'*20000, {'source': 'test'})
        with self.assertRaisesRegex(ValueError, '16000 bytes'):
            self.invoke('full', {}, 'task:big')
        self.assertEqual(len(self.invoke('field', {'offset': 2, 'limit': 10}, 'task:big')['value']), 10)

    def test_capability_contract_describes_all_options_and_read_only(self):
        spec = self.inspector.list_capabilities()[0]
        self.assertEqual(spec['execution_type'], 'mutable_read')
        for part in ('count, sum, min, max', 'field and equals', 'schema/rows table contract', '16000', 'explicit path'):
            self.assertIn(part, spec['description'])

    def test_arbitrary_record_is_not_assumed_to_be_a_table(self):
        r = self.agent._controller.runtime
        value = {'schema': {'foo': 'unsupported'}, 'rows': [{'foo': 1}]}
        r.create_binding('task', {'id': 'task:record', 'name': 'record', 'data_type': 'json'})
        r.resolve_binding('task', 'task:record', value, {'source': 'test'})
        with self.assertRaisesRegex(ValueError, 'requires a list'):
            self.invoke('rows', {}, 'task:record')
        self.assertEqual(self.invoke('rows', {'path': ['rows']}, 'task:record')['rows'], value['rows'])

    def test_exact_reference_writer_unchanged(self):
        writer = SpreadsheetFixture(self.tmp.name)
        decision = {'kind': 'tool', 'name': 'write_spreadsheet', 'arguments': {'path': '/workspace/report.xlsx', 'rows_json': {'$ref': {'binding': 'writer:rows', 'path': []}}}}
        agent = TulgaAgent(FakeClient([decision, {'kind': 'respond', 'text': 'done'}]), CombinedBackend(writer), artifact_root=Path(self.tmp.name)/'writer-artifacts')
        task = agent.submit('write', task_id='writer', inputs={'rows': EXPECTED}, budget=3)
        agent.advance()
        self.assertEqual(agent.inspect(task)['status'], 'completed')
        self.assertEqual(writer.received, [EXPECTED])
        from openpyxl import load_workbook
        book = load_workbook(Path(self.tmp.name)/'report.xlsx')
        self.addCleanup(book.close)
        self.assertEqual(list(book.active.values), [tuple(x) for x in json.loads(EXPECTED)])


class InspectionRepeatFeedbackTests(unittest.TestCase):
    def test_repeated_read_is_blocked_and_feedback_is_read_only(self):
        bad = {'kind': 'tool', 'name': 'inspect_binding', 'arguments': {'binding': 'task:table', 'operation': 'aggregate', 'options': '{"column":"days","function":"sum"}'}}
        with tempfile.TemporaryDirectory() as tmp:
            inspector = ScopedInspector()
            agent = TulgaAgent(FakeClient([bad, bad, bad]), CombinedBackend(inspector), artifact_root=Path(tmp)/'artifacts')
            task = agent.submit('test', task_id='task', inputs={'table': TABLE}, budget=4)
            agent.advance(max_steps=3)
            state = agent._controller.runtime.agent_state['__flat_reactive__'][task]
            errors = [x['error'] for x in state['history'] if 'error' in x]
            self.assertIn('unsupported options', errors[0])
            self.assertIn('read-only action was not executed', errors[1])
            self.assertNotIn('reconcile', errors[1])
            self.assertEqual(agent.inspect(task)['status'], 'blocked')
            self.assertEqual(len(state['failures']), 1)


if __name__ == '__main__':
    unittest.main()
