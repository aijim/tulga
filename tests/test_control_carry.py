import tempfile
import unittest
from pathlib import Path
from tulga.runtime.unified import Action, ActionRegistry, ControlExecutor, TaskRuntime
from tulga.runtime.execution_binding.references import resolve_reference
from tulga.runtime.unified.core import ScopedStore


class CarryTests(unittest.TestCase):
    def setUp(self):
        self.registry = ActionRegistry()
        self.calls = []
        self.registry.register(Action('add', self.add, {'prior': 'int', 'item': 'int'}, 'int'))
        self.registry.register(Action('check', lambda value: value != 2, {'value': 'int'}, 'bool'))
        self.registry.register(Action('require_true', lambda ok: ok, {'ok': 'bool'}, 'bool', precondition=lambda args: args['ok'] is True))
        self.runtime = TaskRuntime(self.registry)
        self.runtime.create_task('root', task_id='root')
        self.control = ControlExecutor(self.runtime)

    def add(self, prior, item):
        self.calls.append((prior, item))
        return prior + item

    def spec(self, values, policy='collect'):
        return {'control': 'foreach', 'collection': values, 'on_failure': policy,
                'carry': {'initial': 0, 'from_output': 'next'}, 'body': {
                    'control': 'sequence', 'steps': [
                        {'id': 'check', 'action': 'check', 'arguments': {'value': {'$input': 'item'}}},
                        {'id': 'require', 'action': 'require_true', 'arguments': {'ok': {'$step': 'check'}}},
                        {'id': 'sum', 'action': 'add', 'arguments': {'prior': {'$input': 'carry'}, 'item': {'$input': 'item'}}},
                    ], 'outputs': {'next': {'$step': 'sum'}}}}

    def result(self, spec, inputs=None):
        return self.runtime.retrieve_binding('root', self.control.execute('root', spec, inputs)).value

    def test_ordered_carry_and_failed_verification(self):
        result = self.result(self.spec([1, 2, 3, 4]))
        self.assertEqual(self.calls, [(0, 1), (1, 3), (4, 4)])
        self.assertEqual(result['carry'], 8)
        self.assertEqual([x['status'] for x in result['results']], ['completed', 'failed', 'completed', 'completed'])
        # False is a valid boolean; require_true's precondition is what fails.
        self.assertIn('precondition', result['results'][1]['error'])
        self.assertTrue(any(receipt.get('result') is False or receipt.get('result_ref') for receipt in self.runtime.receipts.values()))

    def test_empty_and_initial_projection(self):
        spec = self.spec([])
        spec['carry']['initial'] = {'$input': 'state', 'path': ['counts', 0]}
        self.assertEqual(self.result(spec, {'state': {'counts': [9]}}), {'results': [], 'carry': 9})
        self.assertEqual(self.calls, [])

    def test_fail_fast_retains_carry_and_receipts(self):
        with self.assertRaisesRegex(ValueError, 'precondition'):
            self.control.execute('root', self.spec([1, 2, 3], 'fail_fast'))
        self.assertEqual(self.calls, [(0, 1)])
        foreach = next(f for f in self.runtime.frames.values() if f.parent == 'root')
        b = self.runtime.retrieve_archived_binding('root', foreach.id + ':carry')
        self.assertEqual(b.value, 1)
        self.assertEqual(b.provenance[-1]['index'], 0)
        self.assertGreaterEqual(len(self.runtime.receipts), 4)
        self.assertTrue(self.runtime.retrieve_archived_history('root', foreach.id))

    def test_invalid_specs_before_external_effects(self):
        for carry in ({'initial': 0}, {'from_output': 'next'}, {'initial': 0, 'from_output': 'missing'}, {'initial': 0, 'from_output': 'next', 'extra': 1}, None):
            spec = self.spec([1]); spec['carry'] = carry
            with self.subTest(carry=carry), self.assertRaises(ValueError): self.control.execute('root', spec)
        spec = self.spec([1]); spec['concurrency'] = 2
        with self.assertRaises(ValueError): self.control.execute('root', spec)
        for name in ('carry', 'item', 'index'):
            with self.subTest(name=name), self.assertRaises(ValueError): self.control.execute('root', self.spec([1]), {name: 10})
        nested = {'control': 'sequence', 'steps': [
            {'id': 'effect', 'action': 'add', 'arguments': {'prior': 0, 'item': 1}},
            {'id': 'loop', 'capability': self.spec([1]), 'inputs': {'carry': 9}},
        ], 'outputs': {}}
        with self.assertRaises(ValueError): self.control.execute('root', nested)
        self.assertEqual(self.calls, [])
        self.assertEqual(len(self.runtime.frames), 1)

    def test_nested_scope_refs_and_projection(self):
        seen = []
        def goal(frame, goal, inputs):
            seen.append((inputs['item'], inputs['carry']))
            bid = frame + ':advice'
            self.runtime.create_binding(frame, {'id': bid, 'name': 'advice', 'data_type': 'dict'})
            self.runtime.resolve_binding(frame, bid, {'text': str(inputs['item'])}, {'source': 'goal'})
            return {'advice': {'$ref': {'binding': bid, 'path': ['text']}}}
        control = ControlExecutor(self.runtime, goal)
        body = {'control': 'sequence', 'steps': [
            {'id': 'local', 'capability': {'control': 'subtask', 'goal': 'learn', 'outputs': ['advice']},
             'inputs': {'item': {'$input': 'item'}, 'carry': {'$input': 'carry'}}},
        ], 'outputs': {'next': {'$step': 'local', 'path': ['advice']}}}
        spec = {'control': 'foreach', 'collection': ['first', 'second'],
                'carry': {'initial': None, 'from_output': 'next'}, 'body': body}
        bid = control.execute('root', spec)
        output = self.runtime.retrieve_binding('root', bid).value
        self.assertEqual(seen[0], ('first', None))
        self.assertEqual(seen[1][0], 'second')
        self.assertEqual(resolve_reference(ScopedStore(self.runtime, 'root'), seen[1][1]['$ref']), 'first')
        self.assertEqual(resolve_reference(ScopedStore(self.runtime, 'root'), output['carry']['$ref']), 'second')
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'snapshot'; self.runtime.save(path)
            restored = TaskRuntime.load(path, self.registry)
            self.assertEqual(resolve_reference(ScopedStore(restored, 'root'), output['carry']['$ref']), 'second')

    def test_field_projection_bounds_and_literal_item_isolation(self):
        self.registry.register(Action('identity', lambda x: x, {'x': 'str'}, 'str'))
        body = {'control': 'sequence', 'steps': [
            {'id': 'one', 'action': 'identity', 'arguments': {'x': {'$input': 'item', 'path': ['label']}}},
            {'id': 'two', 'action': 'identity', 'arguments': {'x': {'$step': 'one', 'path': []}}},
        ], 'outputs': {'next': {'$step': 'two'}}}
        spec = {'control': 'foreach', 'collection': [{'label': 'alpha'}, {'label': 'beta'}],
                'carry': {'initial': '', 'from_output': 'next'}, 'body': body}
        result = self.result(spec)
        self.assertEqual([x['next'] for x in result['results']], ['alpha', 'beta'])
        self.assertEqual(result['carry'], 'beta')
        body['steps'][0]['arguments']['x']['path'] = [True]
        with self.assertRaises(ValueError): self.control.execute('root', spec)

    def test_failed_trace_is_archived_and_advice_unchanged(self):
        seen = []
        def goal(frame, objective, inputs):
            seen.append((inputs['item'], inputs['carry']))
            trace = frame + ':trace'
            self.runtime.create_binding(frame, {'id': trace, 'name': 'raw trace', 'data_type': 'dict'})
            # Trace records only this item, not a recursively embedded input trace.
            self.runtime.resolve_binding(frame, trace, {'item': inputs['item']}, {'source': 'runner'})
            if inputs['item'] == 'bad': raise ValueError('unsuccessful exploration')
            return {'advice': 'advice for ' + inputs['item']}
        control = ControlExecutor(self.runtime, goal)
        spec = {'control': 'foreach', 'collection': ['a', 'bad', 'b'], 'on_failure': 'collect',
                'carry': {'initial': 'initial', 'from_output': 'advice'},
                'body': {'control': 'subtask', 'goal': 'explore', 'outputs': ['advice']}}
        value = self.runtime.retrieve_binding('root', control.execute('root', spec)).value
        self.assertEqual(seen, [('a', 'initial'), ('bad', 'advice for a'), ('b', 'advice for a')])
        self.assertEqual(value['carry'], 'advice for b')
        failed = next(f for f in self.runtime.frames.values() if f.status == 'cancelled')
        archived = self.runtime.retrieve_archived_binding(failed.parent, failed.id + ':trace')
        self.assertEqual(archived.value, {'item': 'bad'})

    def test_fail_fast_keeps_referenced_committed_carry(self):
        def goal(frame, objective, inputs):
            if inputs['item'] == 2: raise ValueError('failure')
            bid = frame + ':info'
            self.runtime.create_binding(frame, {'id': bid, 'name': 'info', 'data_type': 'str'})
            self.runtime.resolve_binding(frame, bid, 'stable', {})
            return {'next': {'$ref': {'binding': bid, 'path': []}}}
        runner = ControlExecutor(self.runtime, goal)
        spec = {'control': 'foreach', 'collection': [1, 2],
                'carry': {'initial': None, 'from_output': 'next'},
                'body': {'control': 'subtask', 'goal': 'work', 'outputs': ['next']}}
        with self.assertRaisesRegex(ValueError, 'failure'): runner.execute('root', spec)
        foreach = next(f for f in self.runtime.frames.values() if f.parent == 'root')
        value = self.runtime.retrieve_archived_binding('root', foreach.id + ':carry').value
        self.assertEqual(resolve_reference(ScopedStore(self.runtime, 'root'), value['$ref']), 'stable')


if __name__ == '__main__': unittest.main()
