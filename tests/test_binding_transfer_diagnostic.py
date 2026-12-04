import unittest
from experiments.binding_transfer_diagnostic import exercise
class TransferTests(unittest.TestCase):
 def test_artifact_reference_passes_exact_value_without_model(self):
  r=exercise();self.assertTrue(r['artifact_backed']);self.assertTrue(r['scope_denied']);self.assertTrue(r['snapshot_restored']);self.assertTrue(r['exact_destination_value']);self.assertEqual(r['successful_sink_calls'],1);self.assertEqual(r['source_rows'],2000);self.assertGreater(r['source_bytes'],16000);self.assertNotIn('value',r['binding_view'])
