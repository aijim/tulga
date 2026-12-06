import tempfile
import unittest
from pathlib import Path

from tulga.runtime.unified import Action, ActionRegistry, ControlExecutor, TaskRuntime


class ControlTests(unittest.TestCase):
    def setUp(self):
        registry = ActionRegistry()
        registry.register(Action('double', lambda x: x * 2, {'x': 'int'}, 'int'))
        self.runtime = TaskRuntime(registry)
        self.runtime.create_task('root', task_id='root')
        self.control = ControlExecutor(self.runtime)

    def sequence(self):
        return {'control': 'sequence', 'steps': [
            {'id': 'first', 'action': 'double', 'arguments': {'x': {'$input': 'item'}}},
            {'id': 'second', 'action': 'double', 'arguments': {'x': {'$step': 'first'}}},
        ], 'outputs': {'answer': {'$step': 'second'}}}

    def test_foreach_sequence_scopes_receipts_and_restore(self):
        spec = {'control': 'foreach', 'collection': {'$input': 'values'}, 'body': self.sequence()}
        bid = self.control.execute('root', spec, {'values': [2, 3]})
        self.assertEqual(self.runtime.retrieve_binding('root', bid).value, [{'answer': 8}, {'answer': 12}])
        self.assertEqual(len(self.runtime.receipts), 4)
        children = [f for f in self.runtime.frames.values() if f.parent != 'root' and f.parent is not None]
        self.assertEqual(len(children), 2)
        self.assertTrue(all(f.status == 'completed' and not f.history and f.archived_history for f in children))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'state.json'
            self.runtime.save(path)
            restored = TaskRuntime.load(path, self.runtime.registry)
            self.assertEqual(restored.retrieve_binding('root', bid).value, [{'answer': 8}, {'answer': 12}])
            self.assertEqual(len(restored.receipts), 4)

    def test_goal_scope_and_collect_failure(self):
        def goal(frame, objective, inputs):
            if inputs['item'] == 2:
                raise ValueError('bad item')
            return {'answer': inputs['item'] + 1}
        runner = ControlExecutor(self.runtime, goal)
        spec = {'control': 'foreach', 'collection': [1, 2, 3], 'on_failure': 'collect',
                'body': {'control': 'subtask', 'goal': 'process item', 'outputs': ['answer']}}
        bid = runner.execute('root', spec)
        self.assertEqual(self.runtime.retrieve_binding('root', bid).value, [
            {'status': 'completed', 'value': {'answer': 2}},
            {'status': 'failed', 'error': 'bad item'},
            {'status': 'completed', 'value': {'answer': 4}}])
        self.assertEqual(sum(f.status == 'cancelled' for f in self.runtime.frames.values()), 1)

    def test_fail_fast_and_preflight(self):
        spec = {'control': 'foreach', 'collection': [1, 'wrong', 3], 'body': self.sequence()}
        with self.assertRaises(Exception):
            self.control.execute('root', spec)
        self.assertEqual(len(self.runtime.receipts), 2)
        self.assertTrue(all(f.status in ('completed', 'cancelled') for f in self.runtime.frames.values() if f.id != 'root'))
        with self.assertRaises(ValueError):
            self.control.execute('root', {'control': 'foreach', 'collection': [], 'body': self.sequence(), 'concurrency': 2})
        with self.assertRaises(ValueError):
            self.control.execute('root', {'control': 'subtask', 'goal': 'x', 'outputs': []})

    def test_nested_capability_and_output_contract(self):
        runner = ControlExecutor(self.runtime, lambda f, g, i: {'result': i['n']})
        spec = {'control': 'sequence', 'steps': [
            {'id': 'local', 'capability': {'control': 'subtask', 'goal': 'return n', 'outputs': ['result']}, 'inputs': {'n': 4}},
        ], 'outputs': {'value': {'$step': 'local'}}}
        bid = runner.execute('root', spec)
        self.assertEqual(self.runtime.retrieve_binding('root', bid).value, {'value': {'result': 4}})
        bad = ControlExecutor(self.runtime, lambda f, g, i: {'extra': 1})
        with self.assertRaises(ValueError):
            bad.execute('root', {'control': 'subtask', 'goal': 'x', 'outputs': ['result']})


if __name__ == '__main__':
    unittest.main()
