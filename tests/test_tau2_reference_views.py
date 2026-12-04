import os,subprocess,sys,unittest
class ImportModeTests(unittest.TestCase):
 def test_condition_required_and_allowed(self):
  env=dict(os.environ,TULGA_REFERENCE_CONDITION='reference_contract');r=subprocess.run([sys.executable,'-c','import experiments.cross_tau2_binding_selection'],env=env,capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr[-500:])

 def test_compact_view_hides_result_in_bindings_history_and_conversation(self):
  code="""
import json
from experiments.cross_tau2_binding_selection import ViewClient
from agent.model_client import ModelResponse
class Client:
 def complete(self,prompt):
  x=json.loads(prompt);assert 'SECRET-VALUE' not in json.dumps(x);return ModelResponse('{}')
c=ViewClient(Client());p={'goal':'Respond. Public conversation so far: '+json.dumps([{'role':'tool','content':'SECRET-VALUE'}]),'bindings':[{'id':'b','name':'Complete tool result; inspect when view is partial','type':'json','view':'full','complete':True,'size_bytes':30,'value':{'id':'SECRET-VALUE'}}],'history':[{'event':{'id':'result:x','value':'SECRET-VALUE'}}],'instruction':'act'};c.complete(json.dumps(p))
"""
  env=dict(os.environ,TULGA_REFERENCE_CONDITION='compact_optional');r=subprocess.run([sys.executable,'-c',code],env=env,capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr[-500:])
