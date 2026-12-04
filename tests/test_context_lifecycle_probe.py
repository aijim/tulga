import json,unittest
from experiments.context_lifecycle_probe import prepare,build
class ContextLifecycleTests(unittest.TestCase):
 def test_archive_and_missing_evidence_are_distinct(self):
  r=prepare('history_contains_omitted_requirement')
  self.assertEqual(r.frames['child'].status,'completed');self.assertEqual(r.frames['child'].history,[])
  state=build(r,'history_contains_omitted_requirement','D3_state_only');self.assertNotIn('csv',json.dumps(state));self.assertNotIn('completed_subtask_history',state)
  history=build(r,'history_contains_omitted_requirement','D1_full_history');self.assertIn('csv',json.dumps(history))
  r.create_task('unrelated',task_id='unrelated')
  with self.assertRaises(PermissionError):r.retrieve_archived_history('unrelated','child')
 def test_complete_state_is_preserved_after_child_completion(self):
  r=prepare('exported_state_sufficient');p=build(r,'exported_state_sufficient','D3_state_only');self.assertEqual(p['bindings']['preferred report format'],'csv');self.assertEqual(p['bindings']['calculated expense total'],'10.30')
