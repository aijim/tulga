import json
import unittest

from experiments.inference_recording import snapshot_request


class InferenceRecordingTests(unittest.TestCase):
    def test_snapshot_is_independent_and_does_not_change_request(self):
        history = [{'role': 'user', 'content': 'first'}]
        prompt = {'history': history, 'settings': {'values': [1]}}
        request, snapshot = snapshot_request(prompt)
        history.append({'role': 'tool', 'content': 'second'})
        prompt['settings']['values'].append(2)
        self.assertEqual(json.loads(request), snapshot)
        self.assertEqual(snapshot['history'], [{'role': 'user', 'content': 'first'}])
        self.assertEqual(snapshot['settings']['values'], [1])

    def test_redaction_applies_only_to_recorded_copy(self):
        prompt = {'authorization': 'Bearer ' + 'examplecredential123456', 'message': 'safe'}
        request, snapshot = snapshot_request(prompt)
        self.assertEqual(json.loads(request), prompt)
        self.assertEqual(snapshot['authorization'], '[REDACTED]')
        self.assertEqual(snapshot['message'], 'safe')

    def test_serialization_modes_match_original_call_sites(self):
        prompt = {'value': object()}
        request, snapshot = snapshot_request(prompt)
        self.assertEqual(json.loads(request), snapshot)
        with self.assertRaises(TypeError):
            snapshot_request(prompt, default=None)


if __name__ == '__main__':
    unittest.main()
