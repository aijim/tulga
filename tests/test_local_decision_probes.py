import json,os,subprocess,sys,unittest
from pathlib import Path

class LocalDecisionProbes(unittest.TestCase):
 def test_dataset_is_predeclared_and_self_consistent(self):
  data=json.loads(Path('experiments/local_decision_cases.json').read_text());cases=data['cases']
  self.assertEqual(len(cases),9);self.assertEqual(sum(x['split']=='development' for x in cases),5)
  self.assertEqual(sum(x['split']=='holdout' for x in cases),4);self.assertEqual(len({x['id'] for x in cases}),9)
  for case in cases:
   self.assertTrue(Path(case['source'].split('#')[0]).is_file());self.assertTrue(set(case['expected'])<=set(case['tools']))
   self.assertTrue(case['goal']);self.assertTrue(case['evidence'])
 def test_summary_preserves_invalid_clarification(self):
  if not Path('results/local_decision_evaluation_20261205/full.json').is_file():self.skipTest('local model records unavailable')
  p=subprocess.run([sys.executable,'-m','experiments.summarize_local_decisions'],capture_output=True,text=True,check=True,env={k:v for k,v in os.environ.items() if k not in ('OPENAI_API_KEY','RUN_MODEL_TESTS')},timeout=10)
  data=json.loads(p.stdout);row=next(x for x in data['cases'] if x['case']=='clarification' and x['condition']=='L2')
  self.assertTrue(row['structural_match']);self.assertFalse(row['manual_action_match']);self.assertEqual(data['summary']['L3']['plan_valid'],0)
if __name__=='__main__':unittest.main()
