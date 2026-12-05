import json,os,subprocess,sys,unittest
from pathlib import Path

class ConfiguredAttendanceOffline(unittest.TestCase):
 def test_recorded_fixture_workflow(self):
  paths=['results/workplace_regression_20261205/readiness/attendance_source.csv','results/offline_architecture_20261205/attendance_rosters.json','results/workplace_regression_20261205/runs/hr-check-attendance-multiple-days-department-with-chat/H/independent_attendance_check.json']
  if not all(Path(p).is_file() for p in paths):self.skipTest('private recorded attendance fixtures are not present')
  env=os.environ.copy();env.pop('OPENAI_API_KEY',None);env.pop('RUN_MODEL_TESTS',None)
  p=subprocess.run([sys.executable,'-m','experiments.configured_attendance_offline'],capture_output=True,text=True,env=env,timeout=30,check=True)
  r=json.loads(p.stdout);self.assertEqual(r['status'],'completed');self.assertEqual(r['verified_metrics'],18)
  self.assertEqual(r['department_rows'],6);self.assertEqual(r['model_calls'],0);self.assertEqual(r['native_export_calls'],0)
  self.assertTrue(r['source_preserved']);self.assertFalse(r['host_intermediate_processing'])
if __name__=='__main__':unittest.main()
