"""Offline checks for the history condition's shared-capability bridge."""
import tempfile
import time
import unittest
from pathlib import Path

from experiments.workplace_regression_driver import _history
from tests.test_flat_reactive import Echo
from tests.test_hybrid_agent import FakeClient
from tulga import TulgaAgent


class HistoryBridgeTest(unittest.TestCase):
    def test_capability_result_and_binding_are_recorded(self):
        client = FakeClient([{'kind': 'tool', 'name': 'echo', 'arguments': {'value': 'hello'}},
                             {'kind': 'respond', 'text': 'done'}])
        with tempfile.TemporaryDirectory() as directory:
            agent = TulgaAgent(client, Echo(), artifact_root=Path(directory) / 'artifacts', artifact_threshold=1)
            result = _history(client, agent, 'echo hello', {}, time.monotonic() + 10, 2)
            self.assertEqual(result['status'], 'completed')
            self.assertEqual([item['name'] for item in result['actions']], ['echo'])
            self.assertEqual(result['actions'][0]['result']['status'], 'completed')
            self.assertEqual(agent._controller.runtime.retrieve_binding('history', result['actions'][0]['binding_id']).resolution, 'resolved')

    def test_deadline_does_not_call_model(self):
        client = FakeClient([])
        agent = TulgaAgent(client, Echo())
        result = _history(client, agent, 'echo hello', {}, time.monotonic() - 1, 2)
        self.assertEqual((result['status'], result['reason']), ('blocked', 'deadline'))
        self.assertEqual(result['actions'], [])


if __name__ == '__main__':
    unittest.main()
