import json
import unittest
from experiments.workplace_metered_proxy import prepare

class MeteredProxyTests(unittest.TestCase):
    def test_adds_declared_bound_without_changing_messages(self):
        body = {'model':'gpt-4.1-mini', 'messages':[{'role':'user','content':'fixture'}]}
        result = prepare(json.dumps(body).encode(), 1024)
        self.assertEqual(result['messages'], body['messages'])
        self.assertEqual(result['max_tokens'], 1024)
    def test_preserves_existing_smaller_bound(self):
        result = prepare(b'{"model":"gpt-4.1-mini","max_tokens":100}', 1024)
        self.assertEqual(result['max_tokens'], 100)
    def test_rejects_unbounded_or_unapproved_requests(self):
        for body in ({'model':'unapproved'}, {'model':'gpt-4.1-mini','stream':True},
                     {'model':'gpt-4.1-mini','max_tokens':1025},
                     {'model':'gpt-4.1-mini','max_completion_tokens':0}):
            with self.subTest(body=body), self.assertRaises(ValueError):
                prepare(json.dumps(body).encode(), 1024)
