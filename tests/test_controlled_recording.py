import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from experiments.controlled_recording import BudgetExceeded, BudgetLedger, InferenceRecorder


class RecordingTests(unittest.TestCase):
    def test_settle_only_after_durable_response_and_known_usage(self):
        with tempfile.TemporaryDirectory() as d, patch.dict('os.environ', {'TULGA_SETTLE_RESERVATIONS':'1'}):
            path = Path(d)/'ledger.json'
            ledger = BudgetLedger(path, 1, 1, 'run')
            rec = InferenceRecorder(Path(d)/'records.json', ledger, 'task', 'test')
            row, started = rec.start('gpt-6.2-sol', 'action', {'prompt':'x'}, 100)
            before = float(json.loads(path.read_text())[0]['reserved_usd'])
            rec.finish(row, started, {'usage':{'input_tokens':100, 'output_tokens':10}})
            entry = json.loads(path.read_text())[0]
            self.assertLess(float(entry['reserved_usd']), before)
            self.assertTrue(entry['settled_from_provider_usage'])
            row, started = rec.start('gpt-6.2-sol', 'action', {'prompt':'x'}, 100)
            rec.finish(row, started, {'usage':None})
            self.assertNotIn('settled_from_provider_usage', json.loads(path.read_text())[1])
            row, started = rec.start('gpt-6.2-sol', 'action', {'prompt':'x'}, 100)
            rec.finish(row, started, error=RuntimeError())
            self.assertNotIn('settled_from_provider_usage', json.loads(path.read_text())[2])

    def test_interrupted_snapshot_keeps_previous_complete_record(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'record.json'
            recorder = InferenceRecorder(path, BudgetLedger(Path(d)/'ledger', 1, 1, 'run'), 'task', 'test')
            row, started = recorder.start('gpt-6.2-sol', 'action', {'prompt':'test'}, 100)
            with patch('experiments.controlled_recording.os.replace', side_effect=OSError('interrupted')):
                with self.assertRaises(OSError):
                    recorder.finish(row, started, {'text':'answer'})
            self.assertEqual(json.loads(path.read_text())[0]['status'], 'started')
            self.assertEqual(list(Path(d).glob('.record.json.*')), [])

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
