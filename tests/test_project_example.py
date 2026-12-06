import unittest
from tulga.examples.project_reporting import project_report_workflow
from tulga.adapters.workplace.event_agent import WorkplaceEventAgent
from tests.test_workplace_skill_collection import Backend,contacts
from tests.test_hybrid_agent import FakeClient

class BackendWithFile(Backend):
 def list_capabilities(self):
  return super().list_capabilities()+[{'name':'write_file','description':'write a file','inputs':{'path':'str','content':'str'}},{'name':'read_file','description':'read a file','inputs':{'path':'str'}}]

class ProjectExampleTests(unittest.TestCase):
 def test_workflow_is_valid_and_parameterized(self):
  plan=project_report_workflow({'project':'Apollo','people':['A','B'],'deadline':'2099-01-01T00:00:00+00:00','output_path':'/workspace/report.md'})
  agent=WorkplaceEventAgent(FakeClient([]),BackendWithFile())
  validated=agent.skill_runner.validate_plan(plan)
  self.assertEqual([s.skill for s in validated.steps],['collect_information','interpret_information','native_action'])
  self.assertEqual(validated.steps[0].inputs['recipients'],['A','B'])
  prior=project_report_workflow({'project':'Apollo','people':['A'],'deadline':'2099-01-01T00:00:00+00:00','output_path':'/workspace/report.md','previous_report_path':'/workspace/last.md'})
  self.assertEqual(len(agent.skill_runner.validate_plan(prior).steps),4)
  with self.assertRaises(ValueError):project_report_workflow({'project':'x','people':['A','A'],'deadline':'2099-01-01T00:00:00+00:00','output_path':'/workspace/a.md'})
 def test_nested_missing_reply_is_not_summarized(self):
  from tulga.runtime.unified.skills import _contains_missing_response
  self.assertTrue(_contains_missing_response([[{'name':'A','value':None}],{'value':'prior report'}]))
