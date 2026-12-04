import json
import unittest
from agent.model_client import ModelResponse
from benchmark.binding_selection import CONDITIONS, render_scenario
from benchmark.scenario_generator import generate_scenarios
from benchmark.evaluator import evaluate_selection
from experiments.e01_binding_semantics import run
from experiments.e05_end_to_end import run as run_workflows
from runtime.binding import Binding
from runtime.binding_store import BindingStore
from runtime.dependency_graph import DependencyGraph
from runtime.memory import Memory
from runtime.task_frame import FrameManager, TaskFrame
from runtime.task_state import TaskState
from context.context_manager import build_context
from simulator.event_queue import EventQueue

class PrototypeTests(unittest.TestCase):
    def test_lifecycle_and_copy(self):
        s = BindingStore()
        s.create_binding(Binding('b', 'people', 'List[EntityRef[Person]]'))
        s.resolve_binding('b', ['alice'], 'obs')
        b = s.get_binding('b')
        b.value.append('bob')
        self.assertEqual(s.get_binding('b').value, ['alice'])
        with self.assertRaises(TypeError):
            s.update_binding('b', [1])
        s.invalidate_binding('b', 'correction')
        self.assertEqual(s.get_binding('b').validity, 'stale')
        self.assertEqual(s.get_binding('b').version, 1)

    def test_scope_and_completion(self):
        state = TaskState()
        state.frames.add(TaskFrame('root', 'main', constraints=['source Mary']))
        state.frames.add(TaskFrame('child', 'collect attendees', parent='root', outputs=['out']))
        state.bindings.create_binding(Binding('out', 'attendees', 'list', scope='child'))
        state.bindings.create_binding(Binding('tmp', 'draft', 'str', scope='child'))
        state.bindings.resolve_binding('out', ['Alice'])
        self.assertEqual(build_context(state, 'child', '', required_ids=['out'])['constraints'], ['source Mary'])
        with self.assertRaises(ValueError):
            build_context(state, 'root', '', required_ids=['out'])
        state.frames.complete('child', state.bindings, Memory())
        self.assertEqual(state.bindings.get_binding('out').scope, 'root')
        self.assertEqual(state.bindings.archived('tmp').name, 'draft')

    def test_dependency_and_events(self):
        s = BindingStore()
        for i in ('a', 'b', 'c'):
            s.create_binding(Binding(i, i, 'int'))
            s.resolve_binding(i, 1)
        graph = DependencyGraph()
        graph.add('a', 'b'); graph.add('b', 'c')
        with self.assertRaises(ValueError):
            graph.add('c', 'a')
        self.assertEqual(graph.invalidate('a', s, 'change'), {'b', 'c'})
        self.assertEqual(s.get_binding('a').validity, 'valid')
        q = EventQueue(); q.schedule(2, 'late'); q.schedule(1, 'first'); q.schedule(1, 'second')
        self.assertEqual([q.pop()[1] for _ in range(3)], ['first', 'second', 'late'])

    def test_benchmark_and_runner(self):
        scenarios = generate_scenarios(5, 42)
        self.assertEqual(scenarios, generate_scenarios(5, 42))
        for condition in CONDITIONS:
            self.assertIn('selected_binding_ids', render_scenario(scenarios[0], condition))
        class FakeModel:
            def complete(self, prompt):
                return ModelResponse(json.dumps({'selected_binding_ids': ['b_target']}), 12, 4, 0.1)
        records = list(run(scenarios, FakeModel(), ['name', 'intention']))
        self.assertEqual(len(records), 10)
        self.assertTrue(all(r['metrics']['exact'] == 1 for r in records))
        self.assertEqual(evaluate_selection(['a'], ['b'])['f1'], 0)

    def test_workflows(self):
        results = run_workflows()
        self.assertEqual(len(results['meeting_feedback']['responses']), 3)
        self.assertTrue(results['purchase_approval']['approval_required'])
        self.assertEqual(results['project_reporting']['completion'], 0.7)

if __name__ == '__main__':
    unittest.main()
