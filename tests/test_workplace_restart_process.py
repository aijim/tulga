"""Regression for serialized continuation across distinct Python processes."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

class ProcessRestartTests(unittest.TestCase):
    def test_process_restart_preserves_pending_action_and_budget(self):
        script=r'''
import json,sys
from tulga.adapters.workplace.agent import WorkplaceAgent
from tests.test_hybrid_agent import FakeClient
class Backend:
 def list_capabilities(self):return [{'name':'read_file','description':'Read','inputs':{'path':'str'}}]
 def execute(self,name,args,eid):return {'status':'waiting'}
 def validate(self,name,args):return args
b=Backend();path=sys.argv[2]
if sys.argv[1]=='start':
 a=WorkplaceAgent(FakeClient([{'kind':'tool','name':'read_file','arguments':{'path':'/workspace/a'}}]),b,'Inspect',completion_contract={'required_actions':[{'action':'read_file','arguments':{'path':'/workspace/a'}}]});a.step_budget=7
 result=a.advance();a.save(path);print(json.dumps(result))
else:
 a=WorkplaceAgent.restore(path,FakeClient([{'kind':'respond','text':'done'}]),b);pending=a.state.runtime.agent_state['__skills__']['pending'];eid=next(iter(pending));a.receive_event({'type':'action_result','execution_id':eid,'result':{'status':'completed','value':{'content':'exact'}}});out=a.run_until_idle();print(json.dumps({'outcome':out,'budget':a.step_budget,'steps':a.steps_used,'root':a.state.runtime.frames['tau'].status,'pending_count':len(pending)}))
'''
        with tempfile.TemporaryDirectory() as tmp:
            path=str(Path(tmp)/'state.json')
            first=subprocess.run([sys.executable,'-c',script,'start',path],capture_output=True,text=True,check=True)
            self.assertEqual(json.loads(first.stdout)['status'],'waiting')
            second=subprocess.run([sys.executable,'-c',script,'resume',path],capture_output=True,text=True,check=True)
            result=json.loads(second.stdout);self.assertEqual(result['outcome']['status'],'completed');self.assertEqual(result['root'],'completed');self.assertEqual(result['budget'],7);self.assertEqual(result['steps'],2);self.assertEqual(result['pending_count'],1)
