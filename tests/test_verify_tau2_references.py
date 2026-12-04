import json,tempfile,unittest
from pathlib import Path
from experiments.verify_tau2_references import verify,digest
class VerifierTests(unittest.TestCase):
 def test_independent_hydration_detects_mismatch(self):
  raw={'id':{'$ref':{'binding':'b','path':['id']}}};official={'id':'A'}
  d={'runtime_snapshot':{'bindings':[{'id':'b','value':{'id':'A'},'storage':'inline'}],'archived_bindings':[]},'simulation':{'messages':[{'role':'assistant','tool_calls':[{'name':'get','arguments':official}]}]},'calls':[{'output':json.dumps({'arguments':{'arguments_json':json.dumps(raw)}}),'delegation_events':[{'action':'get','reference_count':1,'argument_sha256':digest(official)}]}]}
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'data.json';p.write_text(json.dumps(d));self.assertEqual(verify(p)['verified_reference_values'],1)
   d['runtime_snapshot']['bindings'][0]['value']['id']='B';p.write_text(json.dumps(d));self.assertEqual(verify(p)['mismatched_calls'],1)
