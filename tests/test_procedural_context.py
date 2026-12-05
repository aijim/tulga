import json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from adapters.tau2.inspectable_reactive import ScopedInspector
from adapters.workplace.browser_backend import CombinedBackend
from adapters.workplace.event_agent import WorkplaceEventAgent
from experiments.workplace_regression_driver import enforce_prompt_limit,RecordedClient
from runtime.unified import TaskRuntime
from runtime.unified.skills import SkillExecutor
from tests.test_flat_reactive import Echo
from tests.test_hybrid_agent import FakeClient

class ProceduralContextTests(unittest.TestCase):
 def make(self,inspection):
  backend=CombinedBackend(Echo(),ScopedInspector()) if inspection else Echo();agent=WorkplaceEventAgent(FakeClient([]),backend);r=agent.runtime;r.create_task('Use the source',constraints=['Keep source intact'],task_id='root')
  r.create_binding('root',{'id':'root:large','name':'report','data_type':'dict','visibility':'descendants'});v={'status':'completed','value':{'text':'prefix'+('x'*50000)+'needle'}};r.resolve_binding('root','root:large',v,{'source':'original','time':'test'})
  r.create_binding('root',{'id':'root:small','name':'number','data_type':'int'});r.resolve_binding('root','root:small',3,{'source':'calculation'})
  agent.skill_runner.state['plans']['root']={'steps':[],'complete':False};agent.skill_runner.state.setdefault('outcomes',{})['root']=[{'error_type':'example','error_details':'preserve failure'}]
  return agent,v
 def test_projected_context_preserves_scope_and_exact_hydration(self):
  agent,v=self.make(True);r=agent.runtime;ctx=agent._skill_planning_context('root');large=next(x for x in ctx['bindings'] if x['id']=='root:large');small=next(x for x in ctx['bindings'] if x['id']=='root:small')
  self.assertFalse(large['complete']);self.assertEqual(large['version'],1);self.assertEqual(large['provenance'][0]['source'],'original');self.assertEqual(small['value'],3);self.assertEqual(ctx['execution_outcomes'][0]['error_details'],'preserve failure')
  self.assertLess(len(json.dumps(ctx)),10000);self.assertEqual(r.retrieve_binding('root','root:large').value,v)
  step={'skill':'native_action','inputs':{'name':'echo','arguments':{'source':{'$output':'large'}}}}
  self.assertEqual(agent.skill_runner._resolve_inputs('root',step)['arguments']['source'],v)
  r.create_subtask('root','inspect',task_id='child');agent._activate('child');result=r.execute_action('child','inspect_binding',{'binding':'root:large','operation':'field','options':json.dumps({'path':['value','text'],'offset':50000,'limit':20})})
  self.assertTrue(result['value']['value'].endswith('needle'))
  r.create_task('other',task_id='other');agent._activate('other')
  with self.assertRaises(PermissionError):r.execute_action('other','inspect_binding',{'binding':'root:large','operation':'preview','options':'{}'})
 def test_no_inspection_or_local_visibility_means_no_hiding(self):
  agent,v=self.make(False);ctx=agent._skill_planning_context('root');self.assertEqual(next(x for x in ctx['bindings'] if x['id']=='root:large')['value'],v)
  agent,v=self.make(True);agent.runtime.store._bindings['root:large'].visibility='local';ctx=agent._skill_planning_context('root');self.assertEqual(next(x for x in ctx['bindings'] if x['id']=='root:large')['value'],v)
 def test_failure_evidence_is_not_projected(self):
  agent,_=self.make(True);r=agent.runtime;r.create_binding('root',{'id':'root:error','name':'failure','data_type':'dict','visibility':'descendants'});value={'status':'failed','error':'x'*40000};r.resolve_binding('root','root:error',value,{'source':'test'});ctx=agent._skill_planning_context('root');self.assertEqual(next(x for x in ctx['bindings'] if x['id']=='root:error')['value'],value)
 def test_snapshot_preserves_original_value_and_projection(self):
  agent,v=self.make(True)
  with tempfile.TemporaryDirectory() as tmp:
   agent.runtime.save(Path(tmp)/'snapshot');r=TaskRuntime.load(Path(tmp)/'snapshot',registry=agent.runtime.registry);agent.runtime=r;agent._attach();self.assertEqual(r.retrieve_binding('root','root:large').value,v);self.assertFalse(next(x for x in agent._skill_planning_context('root')['bindings'] if x['id']=='root:large')['complete'])
 def test_semantic_input_contains_only_explicitly_declared_values(self):
  from runtime.unified.skills import SkillPlanner
  r=TaskRuntime();client=FakeClient([{'status':'resolved','value':'done','question':None}]);runner=SkillExecutor(r,SkillPlanner(client));runner.install('test',{'steps':[{'id':'base','skill':'calculate','goal':'base','inputs':{'values':[1]},'output':'base'}],'complete':False},'root')
  for name,value in [('source_a','DECLARED'),('source_b','UNRELATED')]:r.create_binding('root',{'id':'root:'+name,'name':name,'data_type':'str'});r.resolve_binding('root','root:'+name,value,{'source':'test'})
  runner.extend('root',{'steps':[{'id':'interpret','skill':'interpret_information','goal':'interpret one','inputs':{'observations':[{'$output':'source_a'}],'requirement':'summarize A','expected_type':'str'},'output':'summary'}]})
  runner.run_until_idle();self.assertEqual(client.prompts[0]['observation'],['DECLARED']);self.assertNotIn('UNRELATED',json.dumps(client.prompts[0]))
 def test_prompt_guard_rejects_before_submission_and_logs_only_metadata(self):
  with tempfile.TemporaryDirectory() as tmp:
   path=Path(tmp)/'guard';enforce_prompt_limit('abc',3,path,'test');self.assertFalse(path.exists())
   with self.assertRaises(ValueError):enforce_prompt_limit('secret-value',3,path,'semantic')
   row=json.loads(path.read_text());self.assertEqual(row['status'],'rejected_before_submission');self.assertNotIn('secret',path.read_text());self.assertEqual(os.stat(path).st_mode&0o777,0o600)
 def test_recorded_client_guard_prevents_provider_call(self):
  from types import SimpleNamespace
  with tempfile.TemporaryDirectory() as tmp:
   client=RecordedClient.__new__(RecordedClient);client.model='test';client.reasoning_effort=None;client.recorder=SimpleNamespace(path=Path(tmp)/'inferences.json')
   with patch.dict(os.environ,{'TULGA_MAX_PROMPT_BYTES':'3'}),patch('agent.model_client.OpenAIResponsesClient.complete',side_effect=AssertionError('provider called')) as provider:
    with self.assertRaisesRegex(ValueError,'exceeds configured byte limit'):client.complete('oversized')
   provider.assert_not_called();self.assertEqual(json.loads((Path(tmp)/'guard_rejections.jsonl').read_text())['status'],'rejected_before_submission')

if __name__=='__main__':unittest.main()
