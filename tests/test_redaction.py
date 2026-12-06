import json
import os
import unittest
from unittest.mock import patch

from tulga.runtime.unified.redaction import redact


class RedactionTests(unittest.TestCase):
    def test_nested_headers_json_and_unlabeled_environment_secret(self):
        secret = 'test-secret-value-123456'
        record = {'headers': {'X-Auth-Token': 'private-token'},
                  'arguments': json.dumps({'password': 'private-pass', 'room': 'public-room'}),
                  'output': 'diagnostic ' + secret,
                  'text': 'Authorization: Bearer private-token'}
        with patch.dict(os.environ, {'EXAMPLE_API_KEY': secret}):
            result = redact(record)
        encoded = json.dumps(result)
        for value in (secret, 'private-token', 'private-pass'):
            self.assertNotIn(value, encoded)
        self.assertIn('public-room', encoded)
        self.assertEqual(record['headers']['X-Auth-Token'], 'private-token')

    def test_api_key_pattern_and_non_secret_content(self):
        key = 'sk-proj-' + 'x' * 30
        self.assertNotIn(key, redact('error: ' + key))
        self.assertNotIn('suffix', redact('error: sk-proj-' + '*' * 25 + 'suffix'))
        self.assertEqual(redact({'room': 'a', 'quantity': 3}), {'room': 'a', 'quantity': 3})

    def test_secret_repeated_in_free_text_is_removed(self):
        token = 'private-token-123456789'
        record = {'headers': json.dumps({'X-Auth-Token': token}),
                  'history': 'prior request contained ' + token}
        self.assertNotIn(token, json.dumps(redact(record)))

    def test_planner_keeps_action_arguments_but_redacts_diagnostic_trace(self):
        from tulga.agent.model_client import ModelResponse
        from tulga.runtime.unified.planner import LLMPlanner
        token = 'private-token-123456789'
        class Client:
            def complete(self, prompt):
                return ModelResponse(json.dumps({'kind':'execute_action','name':'test',
                                                 'arguments':{'headers':{'X-Auth-Token':token}}}))
        planner=LLMPlanner(Client())
        result=planner.select_action({'headers':{'X-Auth-Token':token},'description':'token '+token})
        self.assertEqual(result.arguments['headers']['X-Auth-Token'],token)
        self.assertNotIn(token,json.dumps(planner.traces))
