import json
import unittest
from unittest.mock import patch
try:
    from tau2.data_model.message import AssistantMessage, UserMessage, ToolMessage, ToolCall, MultiToolMessage
    from tulga.adapters.tau2.agents import ResearchAgent
    HAS_TAU = True
except ImportError:
    HAS_TAU = False

@unittest.skipUnless(HAS_TAU, 'install pinned tau2 to run integration tests')
class AdapterTests(unittest.TestCase):
    def test_modes_and_incoming_tool_results(self):
        for mode in ('history', 'summary', 'ordinary', 'semantic'):
            with self.subTest(mode=mode):
                prompts = []
                def fake_generate(model, messages, tools=None, call_name=None, **kwargs):
                    prompts.append((call_name, messages))
                    if call_name == 'summary':
                        return AssistantMessage.text('Earlier request: find an order.', usage={'prompt_tokens': 2, 'completion_tokens': 3})
                    if call_name == 'state_update':
                        self.assertIn('valid, stale, or invalid', messages[0].content)
                        return AssistantMessage.text(json.dumps({'bindings': [{'id': 'order', 'name': 'order_id', 'value': '123', 'resolution': 'resolved', 'meaning': 'requested order', 'intention': 'assist user'}]}), usage={'prompt_tokens': 2, 'completion_tokens': 3})
                    return AssistantMessage.text('How can I help?', usage={'prompt_tokens': 2, 'completion_tokens': 3})
                with patch('tulga.adapters.tau2.agents.generate', side_effect=fake_generate):
                    agent = ResearchAgent([], 'policy text', 'model', mode)
                    state = agent.get_init_state()
                    _, state = agent.generate_next_message(UserMessage(role='user', content='Find order 123'), state)
                    _, state = agent.generate_next_message(UserMessage(role='user', content='Please continue'), state)
                    self.assertEqual(agent.archive[-1].content, 'How can I help?')
                    self.assertIn('policy text', prompts[-1][1][0].content)
                    self.assertEqual(len(agent.calls), 2 if mode == 'history' else 3)
                    if mode in ('ordinary', 'semantic'):
                        self.assertEqual(state.store.get_binding('order').value, '123')
                        self.assertEqual(bool(state.store.get_binding('order').meaning), mode == 'semantic')

    def test_multiple_tool_results_remain_paired(self):
        seen = []
        def fake_generate(model, messages, tools=None, call_name=None, **kwargs):
            seen.append(messages)
            return AssistantMessage.text('done')
        with patch('tulga.adapters.tau2.agents.generate', side_effect=fake_generate):
            agent = ResearchAgent([], 'policy', 'model', 'history')
            state = agent.get_init_state([UserMessage(role='user', content='Find items')])
            state.messages.append(AssistantMessage.text('', tool_calls=[ToolCall(id='a', name='get', arguments={}), ToolCall(id='b', name='get', arguments={})]))
            incoming = MultiToolMessage(role='tool', tool_messages=[ToolMessage(id='a', role='tool', content='one'), ToolMessage(id='b', role='tool', content='two')])
            agent.generate_next_message(incoming, state)
            self.assertEqual([m.id for m in seen[-1] if isinstance(m, ToolMessage)], ['a', 'b'])

    def test_update_failure_keeps_history(self):
        prompts = []
        def fake_generate(model, messages, tools=None, call_name=None, **kwargs):
            prompts.append((call_name, messages))
            return AssistantMessage.text('not json' if call_name == 'state_update' else 'OK')
        with patch('tulga.adapters.tau2.agents.generate', side_effect=fake_generate):
            agent = ResearchAgent([], 'policy', 'model', 'semantic')
            state = agent.get_init_state()
            _, state = agent.generate_next_message(UserMessage(role='user', content='important original'), state)
            _, state = agent.generate_next_message(UserMessage(role='user', content='next'), state)
            self.assertEqual(state.processed, 0)
            self.assertTrue(any('important original' in (m.content or '') for m in prompts[-1][1]))

if __name__ == '__main__':
    unittest.main()
