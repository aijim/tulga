import unittest
from experiments.autonomous_inspection import DATA,TARGET,contains_target,Inspector
class InspectionTests(unittest.TestCase):
 def test_fixture_large_and_query_restriction(self):
  import json
  self.assertGreater(len(json.dumps(DATA).encode()),16000);self.assertTrue(contains_target(DATA));self.assertFalse(contains_target({'records':DATA['records'][:5]}))
  b=Inspector('bounded_inspect')
  with self.assertRaises(ValueError):b.validate('inspect_binding',{'binding':'x','operation':'filter','options':'{}'})
  self.assertEqual(TARGET['record_id'],DATA['records'][347]['record_id'])
