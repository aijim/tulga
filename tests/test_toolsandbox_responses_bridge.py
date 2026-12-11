import unittest
from tulga.adapters.toolsandbox.responses import translate


class BridgeTests(unittest.TestCase):
    def test_function_call_and_result_preserve_correlation_and_contract(self):
        messages = [
            {"role": "user", "content": "turn it off"},
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "abc",
                        "type": "function",
                        "function": {"name": "set_radio", "arguments": '{"on":false}'},
                    }
                ],
            },
            {"role": "tool", "tool_call_id": "abc", "content": "ok"},
        ]
        tools = [
            {
                "type": "function",
                "function": {"name": "set_radio", "parameters": {"type": "object"}},
            }
        ]
        out, defs = translate(messages, tools)
        self.assertEqual(
            out[1],
            {
                "type": "function_call",
                "call_id": "abc",
                "name": "set_radio",
                "arguments": '{"on":false}',
            },
        )
        self.assertEqual(
            out[2], {"type": "function_call_output", "call_id": "abc", "output": "ok"}
        )
        self.assertEqual(defs[0]["name"], "set_radio")
