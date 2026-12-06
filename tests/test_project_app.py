import json,subprocess,sys,tempfile,time,unittest
from pathlib import Path
from tulga.examples.project_app import ProjectReportingApp
from tulga import TulgaAgent
from tests.test_hybrid_agent import FakeClient
from tests.test_workplace_skill_collection import Backend

class ProjectApplicationTests(unittest.TestCase):
 def run_session(self,*args):
  p=subprocess.run([sys.executable,'-m','tests.project_session_helper',*map(str,args)],capture_output=True,text=True,check=True,timeout=20)
  return json.loads(p.stdout)
 def test_approval_required_before_requests(self):
  agent=TulgaAgent(FakeClient([]),Backend())
  with self.assertRaises(PermissionError):ProjectReportingApp.start(agent,'/tmp/not-used','t',inputs={},contacts={},approved=False)
  self.assertEqual(agent._controller.runtime.frames,{})
 def test_separate_process_restoration_and_delivery(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'snapshot';start=self.run_session('start',p,60);self.assertEqual(start['pending'],2)
   result=self.run_session('resume',p);self.assertEqual(result['status'],'completed');self.assertEqual(result['sent']['text'],'# Project report');self.assertEqual(result['messages'],2)
 def test_deadline_and_late_reply_after_process_restart(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'snapshot';self.run_session('start',p,1);time.sleep(1.2)
   result=self.run_session('missing',p);self.assertNotEqual(result['status'],'completed');self.assertFalse(result['late_applied']);self.assertFalse(result['report'])
