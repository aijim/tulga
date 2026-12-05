import json
import unittest
from copy import deepcopy

from experiments.lossless_context_dedup import deduplicate, restore_context
from runtime.execution_binding.references import resolve_reference
from runtime.unified.core import ScopedStore, TaskRuntime


class LosslessContextTests(unittest.TestCase):
    def setUp(self):
        self.runtime = TaskRuntime()
        self.runtime.create_task('request', task_id='one')
        self.runtime.create_task('other', task_id='other')
        self.value = {'item': 'value-' * 40, 'nested': [1, 2], 'unicode': '日本'}
        self.runtime.create_binding('one', {'id': 'one:result', 'name': 'result', 'data_type': 'json'})
        self.runtime.resolve_binding('one', 'one:result', self.value,
                                     {'source': 'tau2_tool_result', 'execution_id': 'exec-1'})
        self.view = {'id': 'one:result', 'name': 'result', 'type': 'json', 'view': 'full',
                     'complete': True, 'value': self.value, 'version': 1}
        self.lookup = lambda bid: self.runtime.retrieve_binding('one', bid)

    def prompt(self):
        event = {'id': 'obs', 'timestamp': 'now', 'event': {'payload': {'execution_id': 'exec-1',
                 'result': {'status': 'completed', 'value': json.dumps(self.value, ensure_ascii=False)}}}}
        event_view = {'id': 'obs', 'view': 'full', 'complete': True, 'value': event}
        return {'goal': 'original user instruction', 'constraints': ['keep'],
                'available_actions': [{'name': 'read'}], 'bindings': [deepcopy(self.view)],
                'history': [{'action': 'get', 'result': deepcopy(self.view)},
                            {'event': deepcopy(event_view)}, {'event': deepcopy(event_view)}]}

    def test_exact_roundtrip_and_distinct_events(self):
        original = self.prompt()
        frozen = deepcopy(original)
        result, audit = deduplicate(original, self.lookup)
        self.assertEqual(original, frozen)
        self.assertEqual(len(audit), 3)
        self.assertEqual(restore_context(result, self.lookup), original)
        self.assertEqual(len(result['history']), 3)
        for field in ('goal', 'constraints', 'bindings', 'available_actions'):
            self.assertEqual(result[field], original[field])
        ref = {'binding': 'one:result', 'path': ['nested', 1]}
        self.assertEqual(resolve_reference(ScopedStore(self.runtime, 'one'), ref), 2)
        self.assertEqual(resolve_reference(ScopedStore(self.runtime, 'one'), ref), 2)

    def test_scope_partial_stale_errors_and_unique_raw_bytes_are_preserved(self):
        p = self.prompt()
        projected, audit = deduplicate(p, lambda bid: self.runtime.retrieve_binding('other', bid))
        self.assertEqual(projected, p)
        self.assertEqual(audit, [])
        p['bindings'][0]['complete'] = False
        self.assertEqual(deduplicate(p, self.lookup)[1], [])
        p = self.prompt(); p['bindings'][0]['version'] = 999
        self.assertEqual(deduplicate(p, self.lookup)[1], [])
        p = self.prompt(); p['history'][0]['result']['value'] = {'status': 'failed', 'error': 'important'}
        # A different result or failure is never replaced.
        result, audit = deduplicate(p, self.lookup)
        self.assertEqual(result['history'][0], p['history'][0])
        p = self.prompt(); raw = p['history'][1]['event']['value']['event']['payload']['result']
        raw['value'] = json.dumps(self.value, ensure_ascii=False, separators=(',', ':'))
        result, audit = deduplicate(p, self.lookup)
        self.assertEqual(result['history'][1], p['history'][1])
        self.assertEqual(restore_context(result, self.lookup), p)

    def test_stale_reference_rejected_and_marker_collision_fails_closed(self):
        original = self.prompt()
        result, audit = deduplicate(original, self.lookup)
        self.assertTrue(audit)
        self.runtime.update_binding('one', 'one:result', {'changed': True}, {'source': 'new'}, expected_version=1)
        with self.assertRaises(ValueError):
            restore_context(result, self.lookup)
        p = self.prompt(); p['goal'] = {'$context_payload_ref': 'user data'}
        projected, audit = deduplicate(p, self.lookup)
        self.assertEqual(projected, p)
        self.assertEqual(audit, [])
