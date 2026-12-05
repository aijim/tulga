import json,os,subprocess,sys,unittest
from pathlib import Path

def offline_module(name):
 env=os.environ.copy();env.pop('OPENAI_API_KEY',None);env.pop('RUN_MODEL_TESTS',None)
 p=subprocess.run([sys.executable,'-m',name],capture_output=True,text=True,env=env,timeout=30,check=True)
 return json.loads(p.stdout)

class OfflineHybridExecution(unittest.TestCase):
 def test_reference_hydration_and_context_measurements(self):
  result=offline_module('experiments.offline_hybrid_reference');self.assertEqual(len(result['cases']),7)
  for item in result['cases']:
   self.assertTrue(item['reference_hydrated_exact']);self.assertTrue(item['cross_scope_denied']);self.assertTrue(item['other_principal_denied'])
  self.assertFalse(next(x for x in result['cases'] if x['case']=='large_table')['directly_complete'])
 def test_host_composition_with_recorded_collection(self):
  if not Path('results/workplace_autonomous_hr_v2/resume.json').is_file():self.skipTest('private recorded HR fixture unavailable')
  result=offline_module('experiments.offline_hybrid_execution')
  self.assertEqual(result['reactive_continuation'],'completed');self.assertTrue(result['procedure_reference_hydrated']);self.assertTrue(result['snapshot_restored'])
  self.assertEqual(result['collection']['status'],'completed');self.assertEqual(result['collection']['recorded_interpretations_replayed'],4)
  self.assertTrue(result['collection']['deterministic_step_verified'])
  self.assertTrue(result['collection']['duplicate_rejected']);self.assertEqual(result['collection']['partial_missing_responses'],2)
if __name__=='__main__':unittest.main()
