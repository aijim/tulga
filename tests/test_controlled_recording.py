import json
import tempfile
import unittest
from pathlib import Path
from experiments.controlled_recording import BudgetExceeded, BudgetLedger, InferenceRecorder


class RecordingTests(unittest.TestCase):
    def test_snapshot_redacted_independent_and_persisted_before_response(self):
        with tempfile.TemporaryDirectory() as d:
            ledger = BudgetLedger(Path(d)/'ledger.json', 1, 1, 'run')
            rec = InferenceRecorder(Path(d)/'record.json', ledger, 'task', 'full')
            prompt = {'bindings':[{'id':'b'}], 'available_actions':[{'name':'inspect'}]}
            request = {'prompt': json.dumps(prompt), 'authorization': 'secret-value-long'}
            row, started = rec.start('gpt-6.2-sol', 'action', request, 100, 'medium')
            prompt['bindings'].append({'id':'later'})
            self.assertEqual(json.loads((Path(d)/'record.json').read_text())[0]['status'], 'started')
            rec.finish(row, started, {'text':'ok','usage':{'input_tokens':20}})
            saved = json.loads((Path(d)/'record.json').read_text())[0]
            self.assertEqual(saved['request_snapshot']['authorization'], '[REDACTED]')
            self.assertEqual(saved['visible_bindings'], ['b'])
            self.assertEqual(saved['visible_capabilities'], ['inspect'])
            self.assertEqual(saved['response_snapshot']['text'], 'ok')
            self.assertEqual((Path(d)/'record.json').stat().st_mode & 0o777, 0o600)

    def test_batch_and_run_limits_and_unknown_model_fail_closed(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'ledger.json'
            ledger = BudgetLedger(path, .1, .08, 'a')
            ledger.reserve('gpt-6.2-sol', 1, 100)
            with self.assertRaises(BudgetExceeded): ledger.reserve('gpt-6.2-sol', 10000, 100)
            with self.assertRaises(ValueError): ledger.reserve('unknown', 1, 100)
            ledger2 = BudgetLedger(path, .1, .08, 'b')
            ledger2.reserve('gpt-6.2-sol', 1, 100)
            with self.assertRaises(BudgetExceeded): ledger2.reserve('gpt-6.2-sol', 1, 100)
