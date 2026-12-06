import json,tempfile,unittest
from pathlib import Path
from tulga.runtime.unified import TaskRuntime,Action,ActionRegistry
from tulga.runtime.artifacts.views import binding_view
from tulga.adapters.workplace.inspection import BindingInspectionBackend
from tulga.adapters.workplace.browser_backend import CombinedBackend
from tulga.adapters.workplace.artifact_agent import W2WorkplaceAgent,ArtifactTauAgent
from tests.test_hybrid_agent import FakeClient

class ArtifactBindingTests(unittest.TestCase):
 def test_externalized_versions_restore_and_exact_execution(self):
  with tempfile.TemporaryDirectory() as tmp:
   registry=ActionRegistry();registry.register(Action('count',lambda data:len(data),{'data':'list'},'int'))
   r=TaskRuntime(registry);r.enable_artifacts(Path(tmp)/'artifacts',threshold=16);r.create_task('root',task_id='r');r.create_binding('r',{'id':'b','name':'records','data_type':'list'})
   self.assertEqual(r.store._bindings['b'].storage,'unresolved')
   value=[{'id':'id-'+str(i),'count':i} for i in range(30)];r.resolve_binding('r','b',value,{'source':'test'});old=r.agent_state['__information__']['objects'][r.store._bindings['b'].data_ref]['artifact_ref']
   self.assertEqual(r.store._bindings['b'].storage,'shared');self.assertIsNone(r.store._bindings['b'].value);self.assertEqual(r.agent_state['__information__']['objects'][r.store._bindings['b'].data_ref]['provenance'],[{'source':'test'}])
   self.assertEqual(r.execute_action('r','count',{'data':{'$ref':{'binding':'b','path':[]}}}),30)
   self.assertEqual(r.store.artifact_store.get(old),value)
   r.update_binding('r','b',[{'id':'changed'}]*30,{'source':'correction'});self.assertNotEqual(old,r.agent_state['__information__']['objects'][r.store._bindings['b'].data_ref]['artifact_ref']);self.assertEqual(r.store.artifact_store.get(old),value)
   path=Path(tmp)/'snapshot.json';r.save(path);restored=TaskRuntime.load(path,registry);self.assertEqual(restored.retrieve_binding('r','b').value,[{'id':'changed'}]*30)
   self.assertEqual(restored.store.artifact_store.get(old),value)
 def test_small_none_and_corruption(self):
  with tempfile.TemporaryDirectory() as tmp:
   r=TaskRuntime();r.enable_artifacts(Path(tmp)/'a',threshold=5);r.create_task('root',task_id='r');r.create_binding('r',{'id':'n','name':'none','data_type':'json'});r.resolve_binding('r','n',None,{})
   self.assertEqual(r.agent_state['__information__']['objects'][r.store._bindings['n'].data_ref]['storage'],'inline');self.assertIsNone(r.retrieve_binding('r','n').value)
   r.create_binding('r',{'id':'x','name':'data','data_type':'str'});r.resolve_binding('r','x','abcdefghijk',{});ref=r.agent_state['__information__']['objects'][r.store._bindings['x'].data_ref]['artifact_ref']
   (Path(tmp)/'a'/(ref[7:]+'.json')).write_text('tampered')
   with self.assertRaises(ValueError):r.retrieve_binding('r','x')
 def test_w2_large_binding_survives_agent_snapshot(self):
  with tempfile.TemporaryDirectory() as tmp:
   inspector=BindingInspectionBackend();a=W2WorkplaceAgent(FakeClient([]),CombinedBackend(inspector),'test',artifact_root=Path(tmp)/'artifacts');a.agent._open_frame(a.state);f=a.state.active_frame;r=a.state.runtime
   r.create_binding(f,{'id':'big','name':'big','data_type':'str'});r.resolve_binding(f,'big','x'*9000,{'source':'observation'})
   self.assertEqual(r.agent_state['__information__']['objects'][r.store._bindings['big'].data_ref]['storage'],'artifact')
   snapshot=Path(tmp)/'snapshot.json';a.save(snapshot);b=W2WorkplaceAgent.restore(snapshot,FakeClient([]),CombinedBackend(BindingInspectionBackend()))
   self.assertEqual(b.state.runtime.retrieve_binding(f,'big').value,'x'*9000)
   self.assertEqual(b.state.runtime.store._bindings['big'].data_ref,r.store._bindings['big'].data_ref)
 def test_views_are_explicitly_partial_and_nonmutating(self):
  obj={'id':'b','name':'listing','type':'dict','meaning':'listing','value':{'body':'z'*10000,'status':200}}
  view=binding_view(obj);self.assertFalse(view['complete']);self.assertIn('Partial',view['notice']);self.assertEqual(len(obj['value']['body']),10000);self.assertLess(len(json.dumps(view)),3000)
  self.assertEqual(binding_view(obj,'projection',paths=[['status']])['projection']["['status']"],200)
  self.assertTrue(binding_view({'id':'x','name':'x','type':'int','value':5})['complete'])
 def test_inspection_scope_and_rows(self):
  with tempfile.TemporaryDirectory() as tmp:
   inspector=BindingInspectionBackend();backend=CombinedBackend(inspector);a=W2WorkplaceAgent(FakeClient([]),backend,'test',artifact_root=Path(tmp)/'a');r=a.state.runtime
   a.agent._open_frame(a.state);f=a.state.active_frame;r.create_binding(f,{'id':'data','name':'data','data_type':'list'});r.resolve_binding(f,'data',[{'x':i} for i in range(30)],{})
   res=inspector.execute('inspect_binding',{'binding':'data','operation':'rows','options':json.dumps({'offset':5,'limit':3})},'e')['value'];self.assertEqual(res['rows'],[{'x':5},{'x':6},{'x':7}]);self.assertFalse(res['complete'])
   r.create_subtask('tau','sibling',task_id='sibling');r.create_binding('sibling',{'id':'secret','name':'secret','data_type':'str'});r.resolve_binding('sibling','secret','secret',{})
   with self.assertRaises(PermissionError):inspector.execute('inspect_binding',{'binding':'secret','operation':'full','options':'{}'},'e')
   state=Path(tmp)/'state.json';a.save(state);new=W2WorkplaceAgent.restore(state,FakeClient([]),CombinedBackend(BindingInspectionBackend()));self.assertIsInstance(new.agent,ArtifactTauAgent);self.assertEqual(new.state.runtime.retrieve_binding(f,'data').value,[{'x':i} for i in range(30)])

class W2IntegrationTests(unittest.TestCase):
 def test_planner_sees_partial_then_can_inspect_exact_value(self):
  class Source:
   def list_capabilities(self):return [{'name':'fetch','description':'Fetch data','inputs':{'query':'str'}}]
   def validate(self,name,args):return args
   def execute(self,name,args,eid):return {'status':'completed','value':{'status':200,'body':'secret-'+('x'*6000)}}
  class Planner:
   def __init__(self):self.prompts=[]
   def complete(self,prompt):
    from tulga.agent.model_client import ModelResponse
    d=json.loads(prompt);self.prompts.append(d)
    if len(self.prompts)==1:answer={'kind':'tool','name':'fetch','arguments':{'query':'a'}}
    elif len(self.prompts)==2:
     b=d['active_context']['bindings'][0];assert b['view']=='preview' and not b['complete']
     answer={'kind':'tool','name':'inspect_binding','arguments':{'binding':b['id'],'operation':'field','options':json.dumps({'path':['body'],'offset':0,'limit':20})}}
    else:answer={'kind':'respond','text':'done'}
    return ModelResponse(json.dumps(answer))
  with tempfile.TemporaryDirectory() as tmp:
   from tulga.adapters.workplace.browser_backend import CombinedBackend
   inspector=BindingInspectionBackend();planner=Planner();a=W2WorkplaceAgent(planner,CombinedBackend(Source(),inspector),'inspect',artifact_root=Path(tmp)/'a',completion_contract={'required_actions':[{'action':'fetch','arguments':{'query':'a'}}]})
   self.assertEqual(a.advance()['status'],'running');self.assertEqual(a.advance()['status'],'running');self.assertEqual(a.advance()['status'],'completed')
   self.assertEqual(len(a.state.runtime.agent_state['__inspection_log__']),1)
   pending=a.state.runtime.agent_state['__skills__']['pending'];inspected=[x for x in pending.values() if x['action']=='inspect_binding'][0]
   self.assertIn('secret-',inspected['content']);self.assertTrue(any(o['storage']=='artifact' for o in a.state.runtime.agent_state['__information__']['objects'].values()))

class InspectionOperationTests(unittest.TestCase):
 def test_aggregate_exact_decimal_search_and_bounded_full(self):
  with tempfile.TemporaryDirectory() as tmp:
   inspector=BindingInspectionBackend();a=W2WorkplaceAgent(FakeClient([]),CombinedBackend(inspector),'test',artifact_root=Path(tmp)/'a');a.agent._open_frame(a.state);f=a.state.active_frame;r=a.state.runtime
   r.create_binding(f,{'id':'rows','name':'rows','data_type':'list'});r.resolve_binding(f,'rows',[{'price':0.1},{'price':0.2}],{})
   v=inspector.execute('inspect_binding',{'binding':'rows','operation':'aggregate','options':json.dumps({'operation':'sum','field':'price'})},'a')['value'];self.assertEqual(v,{'value':'0.3','numeric_representation':'decimal_string'})
   r.create_binding(f,{'id':'text','name':'text','data_type':'str'});r.resolve_binding(f,'text','a'*20000+'needle',{})
   with self.assertRaises(ValueError):inspector.execute('inspect_binding',{'binding':'text','operation':'full','options':'{}'},'b')
   match=inspector.execute('inspect_binding',{'binding':'text','operation':'search','options':json.dumps({'query':'needle'})},'c')['value'];self.assertEqual(match['matches'][0]['offset'],20000)

class UnicodeInspectionTests(unittest.TestCase):
 def test_search_offsets_are_in_original_string(self):
  with tempfile.TemporaryDirectory() as tmp:
   inspector=BindingInspectionBackend();a=W2WorkplaceAgent(FakeClient([]),CombinedBackend(inspector),'test',artifact_root=Path(tmp)/'a');a.agent._open_frame(a.state);f=a.state.active_frame;r=a.state.runtime
   r.create_binding(f,{'id':'text','name':'text','data_type':'str'});r.resolve_binding(f,'text','Straße needle',{})
   result=inspector.execute('inspect_binding',{'binding':'text','operation':'search','options':json.dumps({'query':'needle'})},'e')['value'];self.assertEqual(result['matches'][0]['offset'],7)
