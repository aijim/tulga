import unittest
from copy import deepcopy
from experiments.scoped_control_helpers import authorize_action, hydrate, local_finish, visible_capabilities, local_inputs, capture_scope_trace
from runtime.unified import Action, ActionRegistry, ControlExecutor, TaskRuntime
from runtime.unified.core import ScopedStore
from runtime.execution_binding.references import resolve_reference


class ScopedControlBridgeTests(unittest.TestCase):
    def setUp(self):
        self.r = TaskRuntime(ActionRegistry())
        self.r.create_task('root', task_id='root')
        self.r.create_subtask('root', 'child', task_id='child')

    def test_root_only_completion_visibility_and_authorization(self):
        capabilities = [{'name': 'supervisor__complete_task'}, {'name': 'other'}]
        self.assertEqual(visible_capabilities(self.r, 'root', capabilities), capabilities)
        self.assertEqual(visible_capabilities(self.r, 'child', capabilities), [{'name': 'other'}])
        authorize_action(self.r, 'root', 'supervisor__complete_task')
        with self.assertRaises(PermissionError): authorize_action(self.r, 'child', 'supervisor__complete_task')
        authorize_action(self.r, 'child', 'other')

    def test_local_finish_and_input_mapping(self):
        self.assertEqual(local_finish({'kind': 'finish', 'result': 1}), {'result': 1})
        with self.assertRaisesRegex(ValueError, 'explicit'): local_finish({'kind': 'finish'})
        self.assertEqual(local_inputs(self.r, 'child', {'item': 2, 'index': 1, 'carry': None, 'requested_context': [1, 2]}),
                         {'item': 2, 'experience': None, 'requested_context': [1, 2]})

    def test_combine_two_pages_and_invalid_inputs(self):
        values = {'b4': [{'id': i} for i in range(20)], 'b5': [{'id': i} for i in range(20, 28)]}
        expression = {'$concat': [{'$binding': 'b4', 'path': []}, {'$binding': 'b5', 'path': []}]}
        combined = hydrate(expression, values)
        self.assertEqual([item['id'] for item in combined], list(range(28)))
        self.assertEqual(len(values['b4']), 20)
        with self.assertRaises(TypeError): hydrate({'$concat': [[1], 2]}, values)
        with self.assertRaises(ValueError): hydrate({'$concat': []}, values)
        with self.assertRaises(KeyError): hydrate({'$concat': [{'$binding': 'missing'}]}, values)

    def test_optional_host_trace_reference_survives_scope_closure(self):
        seen = []
        self.r.registry.register(Action('identity', lambda value: value, {'value': 'int'}, 'int'))
        def goal(frame, objective, inputs):
            seen.append(deepcopy(inputs['carry']))
            self.r.execute_action(frame, 'identity', {'value': inputs['item']}, idempotency_key=frame+':action')
            trace = deepcopy(self.r.frames[frame].history)
            bid = frame + ':trace'
            self.r.create_binding(frame, {'id': bid, 'name': 'execution trace', 'data_type': 'list'})
            self.r.resolve_binding(frame, bid, trace, {'source': 'local execution'})
            return {'result': inputs['item'], 'carry': {'$ref': {'binding': bid, 'path': []}}}
        control = ControlExecutor(self.r, goal)
        spec = {'control': 'foreach', 'collection': [1, 2],
                'carry': {'initial': None, 'from_output': 'carry'},
                'body': {'control': 'subtask', 'goal': 'local', 'outputs': ['result', 'carry']}}
        result = self.r.retrieve_binding('root', control.execute('root', spec)).value
        self.assertIsNone(seen[0]);self.assertIsInstance(seen[1], dict)
        trace = resolve_reference(ScopedStore(self.r, 'root'), result['carry']['$ref'])
        self.assertTrue(any(event['kind'] == 'action_executed' for event in trace))
        self.assertNotIn(seen[1]['$ref']['binding'], str(trace))

    def test_automatic_trace_redaction_and_failed_iteration_keeps_experience(self):
        seen = []
        def goal(frame, objective, inputs):
            rendered = local_inputs(self.r, frame, inputs)
            seen.append(rendered)
            history = [{'decision': {'kind': 'action', 'name': 'read',
                                     'arguments': {'id': inputs['item'], 'access_token': 'private-token'}},
                        'result': {'content': str(inputs['item'])}}]
            trace_ref = capture_scope_trace(self.r, frame, history)
            if inputs['item'] == 2: raise ValueError('failed local work')
            return {'result': inputs['item'], 'experience': trace_ref}
        spec = {'control': 'foreach', 'collection': [1, 2, 3], 'on_failure': 'collect',
                'carry': {'initial': None, 'from_output': 'experience'},
                'body': {'control': 'subtask', 'goal': 'local', 'outputs': ['result', 'experience']}}
        result = self.r.retrieve_binding('root', ControlExecutor(self.r, goal).execute('root', spec)).value
        self.assertEqual([r['status'] for r in result['results']], ['completed', 'failed', 'completed'])
        self.assertEqual(seen[1]['experience'], seen[2]['experience'])
        self.assertEqual(seen[2]['experience']['events'][0]['result']['content'], '1')
        self.assertEqual(seen[2]['experience']['events'][0]['decision']['arguments']['access_token'], '[REDACTED]')
        self.assertNotIn('collection', seen[2]); self.assertNotIn('index', seen[2])
        final_trace = resolve_reference(ScopedStore(self.r, 'root'), result['carry']['$ref'])
        self.assertEqual(final_trace['events'][0]['result']['content'], '3')
        self.assertNotIn('experience', str(final_trace))
        failed = next(f for f in self.r.frames.values() if f.status == 'cancelled')
        failed_trace = self.r.retrieve_archived_binding(failed.parent, failed.id + ':execution_trace')
        self.assertEqual(failed_trace.value['events'][0]['result']['content'], '2')


if __name__ == '__main__': unittest.main()

class BridgeOfflineIntegrationTests(unittest.TestCase):
    def test_model_selected_pagination_carry_and_root_completion(self):
        import importlib, json, os, sys, tempfile, types
        from pathlib import Path
        from unittest.mock import patch
        from agent.model_client import ModelResponse

        class World:
            instance = None
            def __init__(self, **kwargs):
                World.instance = self; self.task = types.SimpleNamespace(instruction='Process all items')
                self.num_interactions = 0; self.completed = False; self.calls = []
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def task_completed(self): return self.completed
            def evaluate(self): return types.SimpleNamespace(to_dict=lambda: {'success': True})

        class Backend:
            def __init__(self, world):
                self.world = world
                self.docs = {n: {'description': n, 'schema': {'type': 'object'}} for n in ('page', 'supervisor__complete_task')}
            def execute(self, name, args, eid):
                self.world.num_interactions += 1; self.world.calls.append(name)
                if name == 'supervisor__complete_task': self.world.completed = True; value = {'ok': True}
                else:
                    number = json.loads(args['arguments_json'])['number']
                    value = [1, 2] if number == 1 else [3]
                return {'status': 'completed', 'value': {'output': json.dumps(value)}}

        choices = [
            {'kind':'action','name':'page','arguments':{'number':1}},
            {'kind':'action','name':'page','arguments':{'number':2}},
            {'kind':'foreach','collection':{'$concat':[{'$binding':'b0'},{'$binding':'b1'}]}, 'goal':'local', 'inputs':{}},
            {'kind':'action','name':'supervisor__complete_task','arguments':{}},
            {'kind':'finish'},  # Missing result must not finish the child.
            {'kind':'finish','result':'first'},
            {'kind':'finish','result':'second'},
            {'kind':'finish','result':'third'},
            {'kind':'action','name':'supervisor__complete_task','arguments':{}},
            {'kind':'finish','result':'done'},
        ]
        prompts = []
        class Client:
            def __init__(self, *args, **kwargs):
                self._client = types.SimpleNamespace(responses=types.SimpleNamespace(create=lambda **kw: None), close=lambda: None)
            def complete(self, prompt):
                prompts.append(json.loads(prompt)); choice = choices[len(prompts)-1]
                return ModelResponse(json.dumps(choice), raw={'usage':{'input_tokens':10,'output_tokens':10}})

        fake = types.ModuleType('appworld'); fake.AppWorld = World
        with patch.dict(sys.modules, {'appworld': fake}), tempfile.TemporaryDirectory() as tmp:
            sys.modules.pop('experiments.appworld_scoped_control_runner', None)
            module = importlib.import_module('experiments.appworld_scoped_control_runner')
            out = str(Path(tmp) / 'run')
            with patch.object(module, 'AppWorldBackend', Backend), patch.object(module, 'OpenAIResponsesClient', Client), \
                 patch.dict(os.environ, {'OPENAI_API_KEY':'offline', 'TULGA_SCOPED_PROVIDER':'openai', 'TULGA_SCOPED_MODEL':'gpt-4.1-mini'}), \
                 patch.object(sys, 'argv', ['runner', 'offline', out]):
                module.main()
            result = json.loads((Path(out)/'result.json').read_text())
            self.assertTrue(result['world_completed'])
            self.assertEqual(World.instance.calls, ['page', 'page', 'supervisor__complete_task'])
            self.assertEqual(result['foreach_invocations'], 1)
            self.assertNotIn('supervisor__complete_task', [c['name'] for c in prompts[3]['available_actions']])
            self.assertTrue(any('explicit result' in x.get('error','') for x in prompts[5]['history']))
            self.assertNotIn('collection', prompts[3]['inputs'])
            self.assertNotIn('index', prompts[3]['inputs'])
            self.assertIsNone(prompts[3]['inputs']['experience'])
            self.assertEqual(prompts[6]['inputs']['item'], 2)
            self.assertEqual(prompts[6]['inputs']['experience']['events'][-1]['decision']['result'], 'first')
            self.assertEqual(prompts[7]['inputs']['experience']['events'][-1]['decision']['result'], 'second')
            self.assertNotIn('first', json.dumps(prompts[7]['inputs']['experience']))
            self.assertEqual(result['model_calls'], 10)
            sys.modules.pop('experiments.appworld_scoped_control_runner', None)
