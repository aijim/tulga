"""Offline regressions for the attendance read-file/CSV integration."""
import json
import tempfile
import unittest
from pathlib import Path

from adapters.workplace.table_processing import TableProcessingBackend
from experiments.offline_workflow_evaluation import FixtureBackend
from runtime.unified.core import TaskRuntime
from runtime.unified.information import InformationResolver


class AttendanceInterfaceDiagnosis(unittest.TestCase):
    def test_live_read_envelope_and_raw_text_are_parsed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workspace = root / 'workspace'
            workspace.mkdir()
            fixture = FixtureBackend(workspace, {'input.csv': b'Name,Department\nExample,Finance\n'})
            fixture.execute('download_document', {'remote_path': 'input.csv', 'path': '/workspace/input.csv'}, 'download')
            fixture_result = fixture.execute('read_file', {'path': '/workspace/input.csv'}, 'read')
            self.assertEqual(set(fixture_result['value']), {'path', 'content'})
            csv_text = fixture_result['value']['content']
            runtime = TaskRuntime()
            runtime.enable_artifacts(root/'artifacts')
            runtime.create_task('parse a CSV', task_id='root')
            for name, value in [('live', fixture_result), ('raw', csv_text)]:
                runtime.create_binding('root', {'id': name, 'name': name, 'data_type': 'json'})
                runtime.resolve_binding('root', name, value, {'source': 'synthetic fixture'})
            backend = TableProcessingBackend(runtime)
            backend.activate_frame('root')
            schema = json.dumps({'Name':'string', 'Department':'string'})
            for name in ('live', 'raw'):
                result = backend.execute('parse_csv_table', {'binding': name, 'schema_json': schema}, 'parse-'+name)
                ref = result['value']['data_ref']
                value = InformationResolver(runtime).get_data(ref, backend._authorization())
                self.assertEqual(value['rows'], [{'Name':'Example','Department':'Finance'}])
                self.assertEqual(runtime.agent_state['__information__']['objects'][ref]['provenance'][0]['input_bindings'], [name])
            snapshot = root/'snapshot.json'; runtime.save(snapshot)
            restored = TaskRuntime.load(snapshot)
            restored_backend = TableProcessingBackend(restored); restored_backend.activate_frame('root')
            result = restored_backend.execute('parse_csv_table', {'binding':'live', 'schema_json':schema}, 'after-restore')
            restored_value = InformationResolver(restored).get_data(result['value']['data_ref'], restored_backend._authorization())
            self.assertEqual(restored_value['rows'], [{'Name':'Example','Department':'Finance'}])

    def test_rejects_unauthorized_malformed_and_oversized_values(self):
        from runtime.data_processing.table import MAX_BYTES
        with tempfile.TemporaryDirectory() as tmp:
            runtime = TaskRuntime(); runtime.enable_artifacts(tmp); runtime.create_task('parse a CSV', task_id='root')
            values = {'valid': {'path':'/workspace/a.csv', 'content':'Name\nExample\n'},
                      'unrelated': {'content':'Name\nExample\n'},
                      'extra': {'path':'/workspace/a.csv','content':'Name\nExample\n','extra':True},
                      'not_text': {'path':'/workspace/a.csv','content':None},
                      'oversized': {'path':'/workspace/a.csv','content':'x'*(MAX_BYTES+1)}}
            for name,value in values.items():
                runtime.create_binding('root', {'id':name,'name':name,'data_type':'json'})
                runtime.resolve_binding('root', name, value, {'source':'synthetic fixture'})
            backend = TableProcessingBackend(runtime); backend.activate_frame('root')
            for name in ('unrelated','extra','not_text','oversized'):
                before = len(runtime.agent_state['__information__']['objects'])
                with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'bounded CSV text required'):
                    backend.execute('parse_csv_table', {'binding':name,'schema_json':'{"Name":"string"}'}, 'rejected')
                self.assertEqual(len(runtime.agent_state['__information__']['objects']), before)
            runtime.create_task('other workspace task', task_id='other'); backend.activate_frame('other')
            with self.assertRaises(PermissionError):
                backend.execute('parse_csv_table', {'binding':'valid','schema_json':'{"Name":"string"}'}, 'denied')

    def test_literal_csv_is_not_a_binding_identifier(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime = TaskRuntime(); runtime.enable_artifacts(tmp); runtime.create_task('parse a CSV', task_id='root')
            backend = TableProcessingBackend(runtime); backend.activate_frame('root')
            with self.assertRaisesRegex(ValueError, 'exact visible binding ID'):
                backend.execute('parse_csv_table', {'binding':'Name\nExample\n', 'schema_json':'{"Name":"string"}'}, 'fail')


if __name__ == '__main__': unittest.main()
