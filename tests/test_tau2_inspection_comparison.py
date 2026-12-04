import os,subprocess,sys,unittest
class InspectionConditionTests(unittest.TestCase):
 def test_all_conditions_load(self):
  for mode in ('full','bounded_none','bounded_inspect','bounded_query'):
   env=dict(os.environ,TULGA_INSPECTION_CONDITION=mode);r=subprocess.run([sys.executable,'-c','import experiments.cross_tau2_inspection_comparison'],env=env,capture_output=True,text=True);self.assertEqual(r.returncode,0,mode+': '+r.stderr[-500:])
