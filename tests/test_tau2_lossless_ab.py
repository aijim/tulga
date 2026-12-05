import importlib.util
import json
import unittest

HAS_TAU2 = importlib.util.find_spec('tau2') is not None


@unittest.skipUnless(HAS_TAU2, 'pinned tau2 not installed')
class Tau2LosslessABTests(unittest.TestCase):
    def test_dedup_retains_exact_reference_execution_and_contracts(self):
        from adapters.tau2.reference_reactive import ReferenceTauAgent
        from experiments.tau2_lossless_ab import DeduplicatedTauAgent
        from tau2.data_model.message import ToolMessage, UserMessage
        from tau2.runner import build_environment
        from tests.test_hybrid_agent import FakeClient

        env = build_environment('retail')
        replies = [{'kind': 'tool', 'name': 'find_user_id_by_email',
                    'arguments': {'arguments_json': '{"email":"sample@example.test"}'}},
                   {'kind': 'tool', 'name': 'get_order_details', 'arguments': {'arguments_json': '{}'}}]
        model = FakeClient(replies)
        agent = DeduplicatedTauAgent(env.get_tools(), env.get_policy(), model)
        state = agent.get_init_state()
        baseline = ReferenceTauAgent(env.get_tools(), env.get_policy(), FakeClient([]), mode='full_history').get_init_state()
        left = [(x.name, x.inputs, x.description) for x in state.agent._controller.runtime.registry.actions.values()]
        right = [(x.name, x.inputs, x.description) for x in baseline.agent._controller.runtime.registry.actions.values()]
        self.assertEqual(left, right)
        first, state = agent.generate_next_message(UserMessage(role='user', content='Find data'), state)
        call = first.tool_calls[0]
        bid = 'tau_turn_1:tool_result_' + call.id
        model.replies[0]['arguments']['arguments_json'] = json.dumps({'order_id': {'$ref': {'binding': bid, 'path': ['order_id']}}})
        value = {'order_id': '#W1234567', 'details': 'data' * 300}
        result = ToolMessage(role='tool', id=call.id, content=json.dumps(value), requestor='assistant', error=False)
        second, state = agent.generate_next_message(result, state)
        self.assertEqual(second.tool_calls[0].arguments, {'order_id': '#W1234567'})
        self.assertTrue(state.backend.delegate.reference_events[-1]['hydration_exact'])
        self.assertTrue(agent.view_client.audits[-1])
        self.assertEqual(agent.view_client.prompts[-1]['goal'].split('Public conversation so far: ')[0],
                         agent.calls[-1]['prompt']['goal'].split('Public conversation so far: ')[0])

    def test_changed_binding_during_projection_falls_back_to_original(self):
        from types import SimpleNamespace
        from agent.model_client import ModelResponse
        from experiments.tau2_lossless_ab import DeduplicatingClient

        value = {'data': 'x' * 400}
        view = {'id': 'b', 'name': 'x', 'type': 'json', 'view': 'full', 'complete': True, 'value': value}
        prompt = {'goal': 'g', 'bindings': [view], 'history': [{'action': 'get', 'result': dict(view)}]}
        calls = []
        def lookup(frame, bid):
            calls.append(1)
            return SimpleNamespace(id='b', value=value, version=1 if len(calls) == 1 else 2,
                                   resolution='resolved', validity='valid', provenance=[])
        class Client:
            def complete(self, text):
                self.received = json.loads(text)
                return ModelResponse('{}')
        base = Client()
        wrapper = DeduplicatingClient(base)
        wrapper.agent = SimpleNamespace(_controller=SimpleNamespace(active_frame='f',
                                        runtime=SimpleNamespace(retrieve_binding=lookup)))
        wrapper.complete(json.dumps(prompt))
        self.assertEqual(base.received, prompt)
        self.assertEqual(wrapper.audits, [[]])
