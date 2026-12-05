"""Network-free execution of the experimental recorder and official orchestrator."""
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

HAS_TAU2 = importlib.util.find_spec('tau2') is not None


@unittest.skipUnless(HAS_TAU2, 'pinned tau2 not installed')
class ControlledSmokeTests(unittest.TestCase):
    def test_simulator_agent_and_budget_recorded_without_network(self):
        from agent.model_client import ModelResponse
        from tau2.data_model.message import AssistantMessage
        import experiments.controlled_tau2_smoke as control
        import tau2.user.user_simulator as user
        import experiments.cross_tau2_pilot as pilot
        previous_agent, previous_client = pilot.TulgaReactiveTauAgent, pilot.OpenAIResponsesClient

        class FakeClient:
            def __init__(self, *args, **kwargs):
                self.model = 'gpt-6.2-sol'
                self.reasoning_effort = 'medium'
                self._client = SimpleNamespace(responses=SimpleNamespace(create=lambda **kw: None))

            def complete(self, prompt):
                return ModelResponse('{"kind":"respond","text":"Cannot complete."}', 100, 20, 0.1,
                                     {'usage': {'input_tokens': 100, 'output_tokens': 20}})

        turns = []
        def fake_user(*args, **kwargs):
            turns.append(1)
            return AssistantMessage.text('Please help.' if len(turns) == 1 else '###STOP###')

        with tempfile.TemporaryDirectory() as d:
            argv = ['controlled', '--task', '0', '--condition', 'full_history', '--output-dir', d]
            with patch.object(control, 'OpenAIResponsesClient', FakeClient), \
                 patch.object(user, 'generate', fake_user), \
                 patch.dict(os.environ, {'OPENAI_API_KEY': 'test-only-placeholder'}), \
                 patch.object(sys, 'argv', argv):
                try:
                    control.run()
                finally:
                    pilot.TulgaReactiveTauAgent, pilot.OpenAIResponsesClient = previous_agent, previous_client
            with open(d + '/0_full_history.json') as f:
                result = json.load(f)
            with open(d + '/0_full_history_inferences.json') as f:
                records = json.load(f)
            with open(d + '/budget_ledger.json') as f:
                reservations = json.load(f)
            self.assertNotIn('error', result)
            self.assertEqual(len(records), len(reservations))
            self.assertIn('agent_decision', {r['purpose'] for r in records})
            self.assertIn('user_simulator', {r['purpose'] for r in records})
            self.assertTrue(all(r['status'] == 'completed' for r in records))

    def test_budget_rejection_stops_before_retry_and_saves_partial_state(self):
        from agent.model_client import ModelResponse
        from tau2.data_model.message import AssistantMessage
        import experiments.controlled_tau2_smoke as control
        import experiments.cross_tau2_pilot as pilot
        import tau2.user.user_simulator as user
        previous_agent, previous_client = pilot.TulgaReactiveTauAgent, pilot.OpenAIResponsesClient
        model_invocations = []

        class FakeClient:
            def __init__(self, *args, **kwargs):
                self.model = 'gpt-6.2-sol'
                self.reasoning_effort = 'medium'
                self._client = SimpleNamespace(responses=SimpleNamespace(create=lambda **kw: None))

            def complete(self, prompt):
                model_invocations.append(1)
                return ModelResponse('{"kind":"respond","text":"Cannot complete."}', 100, 20, 0.1,
                                     {'usage': {'input_tokens': 100, 'output_tokens': 20}})

        def fake_user(*args, **kwargs):
            return AssistantMessage.text('Please help.')

        with tempfile.TemporaryDirectory() as d:
            argv = ['controlled', '--task', '0', '--condition', 'full_history', '--output-dir', d,
                    '--run-budget', '0.01', '--batch-budget', '1']
            with patch.object(control, 'OpenAIResponsesClient', FakeClient), \
                 patch.object(user, 'generate', fake_user), \
                 patch.dict(os.environ, {'OPENAI_API_KEY': 'test-only-placeholder'}), \
                 patch.object(sys, 'argv', argv):
                try:
                    completed = control.run()
                finally:
                    pilot.TulgaReactiveTauAgent, pilot.OpenAIResponsesClient = previous_agent, previous_client
            with open(d + '/0_full_history.json') as f:
                partial = json.load(f)
            with open(d + '/budget_ledger.json') as f:
                reservations = json.load(f)
            self.assertFalse(completed)
            self.assertEqual(partial['status'], 'budget_stopped')
            self.assertIsNone(partial['official_reward'])
            self.assertFalse(partial['official_evaluator_run'])
            self.assertTrue(partial['runtime_snapshot'])
            self.assertEqual(len(reservations), 1)
            self.assertEqual(model_invocations, [])

    def test_simulator_budget_rejection_stops_before_user_call(self):
        from tau2.data_model.message import AssistantMessage
        import experiments.controlled_tau2_smoke as control
        import experiments.cross_tau2_pilot as pilot
        import tau2.user.user_simulator as user
        previous_agent, previous_client = pilot.TulgaReactiveTauAgent, pilot.OpenAIResponsesClient
        user_invocations = []

        class FakeClient:
            def __init__(self, *args, **kwargs):
                self.model = 'gpt-6.2-sol'
                self.reasoning_effort = 'medium'
                self._client = SimpleNamespace(responses=SimpleNamespace(create=lambda **kw: None))

        def fake_user(*args, **kwargs):
            user_invocations.append(1)
            return AssistantMessage.text('Please help.')

        with tempfile.TemporaryDirectory() as d:
            argv = ['controlled', '--task', '0', '--condition', 'full_history', '--output-dir', d,
                    '--run-budget', '0.001', '--batch-budget', '1']
            with patch.object(control, 'OpenAIResponsesClient', FakeClient), \
                 patch.object(user, 'generate', fake_user), \
                 patch.dict(os.environ, {'OPENAI_API_KEY': 'test-only-placeholder'}), \
                 patch.object(sys, 'argv', argv):
                try:
                    completed = control.run()
                finally:
                    pilot.TulgaReactiveTauAgent, pilot.OpenAIResponsesClient = previous_agent, previous_client
            with open(d + '/0_full_history.json') as f:
                partial = json.load(f)
            self.assertFalse(completed)
            self.assertEqual(partial['status'], 'budget_stopped')
            self.assertFalse(partial['official_evaluator_run'])
            self.assertEqual(user_invocations, [])

    def test_deduplicated_condition_runs_through_existing_controller(self):
        from agent.model_client import ModelResponse
        from tau2.data_model.message import AssistantMessage
        import experiments.controlled_tau2_smoke as control
        import experiments.cross_tau2_pilot as pilot
        import tau2.user.user_simulator as user
        previous_agent, previous_client = pilot.TulgaReactiveTauAgent, pilot.OpenAIResponsesClient
        turns = []

        class FakeClient:
            def __init__(self, *args, **kwargs):
                self.model = 'gpt-6.2-sol'
                self.reasoning_effort = 'medium'
                self._client = SimpleNamespace(responses=SimpleNamespace(create=lambda **kw: None))

            def complete(self, prompt):
                return ModelResponse('{"kind":"respond","text":"Cannot complete."}', 100, 20, 0.1,
                                     {'usage': {'input_tokens': 100, 'output_tokens': 20}})

        def fake_user(*args, **kwargs):
            turns.append(1)
            return AssistantMessage.text('Please help.' if len(turns) == 1 else '###STOP###')

        with tempfile.TemporaryDirectory() as d:
            argv = ['controlled', '--task', '0', '--condition', 'deduplicated', '--output-dir', d]
            with patch.object(control, 'OpenAIResponsesClient', FakeClient), \
                 patch.object(user, 'generate', fake_user), \
                 patch.dict(os.environ, {'OPENAI_API_KEY': 'test-only-placeholder'}), \
                 patch.object(sys, 'argv', argv):
                try:
                    completed = control.run()
                finally:
                    pilot.TulgaReactiveTauAgent, pilot.OpenAIResponsesClient = previous_agent, previous_client
            with open(d + '/0_deduplicated.json') as f:
                result = json.load(f)
            self.assertTrue(completed)
            self.assertNotIn('error', result)
            self.assertTrue(result['calls'])
            self.assertIn('deduplication', result['calls'][0])
