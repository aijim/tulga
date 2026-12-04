import json,unittest
from experiments.context_lifecycle_extended import CASES,prepare
class LifecycleExtendedTests(unittest.TestCase):
 def test_case_evidence_export_and_archive_scope(self):
  for name,c in CASES.items():
   r=prepare(name); self.assertIn(c['fact'],json.dumps(r.retrieve_archived_history('root','child')))
   values=[b.value for b in r.find_bindings('root')];self.assertEqual(c['fact'] in values,c['export'])
   r.create_task('unrelated',task_id='unrelated')
   with self.assertRaises(PermissionError):r.retrieve_archived_history('unrelated','child')
