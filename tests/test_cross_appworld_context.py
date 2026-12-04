import json,unittest
from types import SimpleNamespace
from experiments.cross_appworld_context import ContextClient

class FakeClient:
 def complete(self,prompt):self.prompt=json.loads(prompt);return 'ok'
class Runtime:
 def retrieve_binding(self,frame,bid):
  if frame!='task' or bid!='task:data':raise PermissionError()
  return SimpleNamespace(value={'key':'exact'})
 def retrieve_observation(self,oid):return {'observation':'exact'}
class ContextTests(unittest.TestCase):
 def test_selected_hides_other_catalogs_without_losing_directory(self):
  model=FakeClient();client=ContextClient(model,'selected',SimpleNamespace(selected={'notes'}));client.agent=SimpleNamespace(_controller=SimpleNamespace(active_frame='task',runtime=Runtime()))
  p={'available_actions':[{'name':'notes__add'},{'name':'music__play'},{'name':'discover_applications'}],'bindings':[],'history':[]}
  client.complete(json.dumps(p));self.assertEqual([x['name'] for x in model.prompt['available_actions']],['notes__add','discover_applications'])
 def test_full_and_bounded_views(self):
  p={'available_actions':[],'bindings':[{'id':'task:data','complete':False,'preview':'omitted'}],'history':[]}
  for condition in ('full','directory_bounded'):
   model=FakeClient();client=ContextClient(model,condition);client.agent=SimpleNamespace(_controller=SimpleNamespace(active_frame='task',runtime=Runtime()))
   client.complete(json.dumps(p))
   self.assertEqual(model.prompt['bindings'][0]['complete'],condition=='full')
   if condition=='full':self.assertEqual(model.prompt['bindings'][0]['value'],{'key':'exact'})
