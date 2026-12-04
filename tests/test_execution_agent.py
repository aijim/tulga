import json
import unittest
from unittest.mock import patch
try:
    from tau2.environment.tool import as_tool
    from tau2.data_model.message import AssistantMessage, UserMessage, ToolMessage
    from adapters.tau2.execution_agent import ExecutionAgent
    from experiments.execution_binding_pilot import BudgetedOrchestrator
    from tau2.orchestrator.orchestrator import Orchestrator
    AVAILABLE = True
except ImportError:
    AVAILABLE = False

if AVAILABLE:
    def lookup(order_id: str) -> dict:
        """Look up an order."""
        return {'order_id': order_id}
    def use_id(order_id: str) -> str:
        """Use an order id."""
        return order_id

@unittest.skipUnless(AVAILABLE, 'install pinned tau2')
class AgentTests(unittest.TestCase):
    def test_direct_binding_and_reference(self):
        proposals = [
            {'kind': 'tool', 'name': 'lookup', 'arguments': {'order_id': 'abc'}, 'output_binding': {'id': 'order', 'name': 'order', 'data_type': 'object'}},
            {'kind': 'tool', 'name': 'use_id', 'arguments': {'order_id': {'$ref': {'binding': 'order', 'path': ['order_id']}}}},
        ]
        def fake(**kwargs):
            return AssistantMessage.text(json.dumps(proposals.pop(0)), usage={'prompt_tokens': 1, 'completion_tokens': 1}, cost=0)
        with patch('adapters.tau2.execution_agent.generate', side_effect=fake):
            agent = ExecutionAgent([as_tool(lookup), as_tool(use_id)], 'policy', 'model', 'references')
            state = agent.get_init_state()
            result, state = agent.generate_next_message(UserMessage(role='user', content='Find my order'), state)
            self.assertEqual(result.tool_calls[0].arguments, {'order_id': 'abc'})
            msg = ToolMessage(role='tool', id=result.tool_calls[0].id, content='{"order_id":"abc"}')
            result, state = agent.generate_next_message(msg, state)
            self.assertEqual(result.tool_calls[0].arguments, {'order_id': 'abc'})
            self.assertEqual(state.bindings.get('order').value, {'order_id': 'abc'})
            self.assertEqual(agent.action_log[-1]['original_arguments']['order_id']['$ref']['binding'], 'order')

    def test_invalid_reference_is_not_sent(self):
        proposal = {'kind': 'tool', 'name': 'use_id', 'arguments': {'order_id': {'$ref': {'binding': 'missing', 'path': []}}}}
        with patch('adapters.tau2.execution_agent.generate', return_value=AssistantMessage.text(json.dumps(proposal))):
            agent = ExecutionAgent([as_tool(use_id)], 'policy', 'model', 'references')
            result, state = agent.generate_next_message(UserMessage(role='user', content='Do it'), agent.get_init_state())
            self.assertFalse(result.tool_calls)
            self.assertEqual(agent.errors[0]['kind'], 'reference_resolution_error')

    def test_reference_with_wrong_tool_argument_type_is_not_sent(self):
        proposal = {'kind': 'tool', 'name': 'use_id', 'arguments': {'order_id': {'$ref': {'binding': 'number', 'path': []}}}}
        with patch('adapters.tau2.execution_agent.generate', return_value=AssistantMessage.text(json.dumps(proposal))):
            agent = ExecutionAgent([as_tool(use_id)], 'policy', 'model', 'references')
            state = agent.get_init_state()
            state.bindings.create({'id': 'number', 'name': 'number', 'data_type': 'int'})
            state.bindings.resolve('number', 123, {'source': 'test'})
            result, state = agent.generate_next_message(UserMessage(role='user', content='Do it'), state)
            self.assertFalse(result.tool_calls)
            self.assertEqual(agent.errors[0]['kind'], 'action_validation_error')

    def test_invalid_typed_result_is_retained_as_failed_evidence(self):
        proposals = [
            {'kind': 'tool', 'name': 'lookup', 'arguments': {'order_id': 'abc'}, 'output_binding': {'id': 'n', 'name': 'number', 'data_type': 'int'}},
            {'kind': 'respond', 'text': 'Unable to use that result.'},
        ]
        with patch('adapters.tau2.execution_agent.generate', side_effect=lambda **kw: AssistantMessage.text(json.dumps(proposals.pop(0)))):
            agent = ExecutionAgent([as_tool(lookup)], 'policy', 'model', 'direct')
            first, state = agent.generate_next_message(UserMessage(role='user', content='Find it'), agent.get_init_state())
            message = ToolMessage(role='tool', id=first.tool_calls[0].id, content='{"order_id":"abc"}')
            _, state = agent.generate_next_message(message, state)
            binding = state.bindings.get('n')
            self.assertEqual(binding.resolution, 'unresolved')
            self.assertEqual(binding.validity, 'invalid')
            self.assertEqual(binding.provenance[-1]['raw_observation'], message.content)

    def test_internal_budget_and_derived_binding(self):
        proposals = [
            {'kind': 'compute', 'operation': 'count', 'input': {'binding': 'items', 'path': []}, 'output': {'id': 'n', 'name': 'number'}},
            {'kind': 'respond', 'text': 'There are two.'},
        ]
        with patch('adapters.tau2.execution_agent.generate', side_effect=lambda **kw: AssistantMessage.text(json.dumps(proposals.pop(0)))):
            agent = ExecutionAgent([], 'policy', 'model', 'operations')
            agent.internal_quota = 1
            state = agent.get_init_state()
            state.bindings.create({'id': 'items', 'name': 'items'})
            state.bindings.resolve('items', [1, 2], {'source': 'test'})
            result, state = agent.generate_next_message(UserMessage(role='user', content='Count'), state)
            self.assertEqual(agent.internal_count, 1)
            self.assertEqual(state.bindings.get('n').value, 2)
            self.assertEqual(result.content, 'There are two.')

    def test_internal_operations_count_against_step_budget(self):
        from types import SimpleNamespace
        stub = object.__new__(BudgetedOrchestrator)
        stub.agent, stub.max_steps, stub.step_count = SimpleNamespace(internal_count=0, internal_quota=0), 30, 27
        def fake_step(self):
            self.agent.internal_count += 2
            self.step_count += 1
        with patch.object(Orchestrator, 'step', fake_step):
            BudgetedOrchestrator.step(stub)
        self.assertEqual(stub.agent.internal_quota, 2)
        self.assertEqual(stub.step_count, 30)

if __name__ == '__main__': unittest.main()
