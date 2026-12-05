"""Offline native benchmark-harness recording and delegation smoke."""
import json
import os
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch


def test_native_reactive_simulator_and_budget_are_recorded():
    from agent.model_client import ModelResponse
    from tau2.data_model.message import AssistantMessage
    import experiments.controlled_tau2_smoke as control
    import experiments.cross_tau2_pilot as pilot
    import tau2.user.user_simulator as user

    previous_agent, previous_client = pilot.TulgaReactiveTauAgent, pilot.OpenAIResponsesClient
    native_calls = []

    class FakeClient:
        def __init__(self, *args, **kwargs):
            self.model = 'gpt-6.2-sol'
            self.reasoning_effort = 'medium'
            self._client = SimpleNamespace(responses=SimpleNamespace(create=lambda **kw: None))

        def complete_tools(self, prompt, tools):
            native_calls.append(len(tools))
            if len(native_calls) == 1:
                return ModelResponse('', 100, 20, 0.1,
                                     {'usage': {'input_tokens': 100, 'output_tokens': 20}},
                                     [{'id': 'call_1', 'name': 'find_user_id_by_email',
                                       'arguments': json.dumps({'arguments_json': json.dumps({'email': 'nobody@example.com'})})}])
            return ModelResponse('Cannot complete.', 100, 20, 0.1,
                                 {'usage': {'input_tokens': 100, 'output_tokens': 20}})

    turns = []
    def fake_user(*args, **kwargs):
        turns.append(1)
        return AssistantMessage.text('Please help.' if len(turns) == 1 else '###STOP###')

    with tempfile.TemporaryDirectory() as directory:
        argv = ['controlled', '--task', '0', '--condition', 'native_history', '--output-dir', directory]
        with patch.object(control, 'OpenAIResponsesClient', FakeClient), \
             patch.object(user, 'generate', fake_user), \
             patch.dict(os.environ, {'OPENAI_API_KEY': 'test-only-placeholder',
                                     'TULGA_REFERENCE_CONDITION': 'full_history'}, clear=False), \
             patch.object(sys, 'argv', argv):
            try:
                control.run()
            finally:
                pilot.TulgaReactiveTauAgent, pilot.OpenAIResponsesClient = previous_agent, previous_client
        records = json.load(open(directory + '/0_native_history_inferences.json'))
        reservations = json.load(open(directory + '/budget_ledger.json'))
        assert len(native_calls) >= 2 and native_calls[0] > 0
        assert len(records) == len(reservations)
        assert {'agent_decision', 'user_simulator'} <= {r['purpose'] for r in records}
        assert all(r['status'] == 'completed' for r in records)
        assert any('tools' in r['request_snapshot'] for r in records if r['purpose'] == 'agent_decision')
