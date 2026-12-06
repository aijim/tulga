import importlib, json, sys, tempfile, types, unittest
from pathlib import Path
from unittest.mock import patch
from agent.model_client import ModelResponse

class FiveNoteDiagnosticTests(unittest.TestCase):
 def test_paired_offline_experience_and_pre_effect_failure(self):
  fake_appworld=types.ModuleType('appworld');fake_appworld.AppWorld=object
  with patch.dict(sys.modules,{'appworld':fake_appworld}):
   sys.modules.pop('experiments.appworld_five_note_experience',None)
   m=importlib.import_module('experiments.appworld_five_note_experience')
   class World:
    num_interactions=0
    def __init__(self):self.num_interactions=0;self.files={};self.task=types.SimpleNamespace(instruction='Export notes using underscores in file names.')
   class Backend:
    def __init__(self,world):
     self.world=world
     self.docs={n:{'description':n,'schema':{}} for n in ('simple_note__show_note','file_system__create_file')}
    def execute(self,name,args,eid):
     self.world.num_interactions+=1;a=json.loads(args['arguments_json'])
     if name=='supervisor__show_account_passwords':v=[{'account_name':'simple_note','password':'fake'},{'account_name':'file_system','password':'fake'}]
     elif name=='supervisor__show_profile':v={'email':'offline'}
     elif name.endswith('__login'):v={'access_token':'fake'}
     elif name=='simple_note__search_notes':v=[{'note_id':i,'title':f'Note {i}'} for i in range(5)]
     elif name=='simple_note__show_note':v={'note_id':a['note_id'],'title':f"Note {a['note_id']}",'content':f"body-{a['note_id']}"}
     elif name=='file_system__create_file':self.world.files[a['file_path']]=a['content'];v={'message':'File created.'}
     elif name=='file_system__show_file':v={'content':self.world.files[a['file_path']]}
     else:raise AssertionError(name)
     return {'status':'completed','value':{'output':json.dumps(v)}}
   prompts=[]
   class Client:
    def __init__(self,*args,**kwargs):self._client=types.SimpleNamespace(responses=types.SimpleNamespace(create=lambda **kw:None),close=lambda:None)
    def complete(self,text):
     p=json.loads(text);prompts.append(p);hist=p['history'];item=p['inputs']['item'];reads=[h for h in hist if h.get('decision',{}).get('name')=='simple_note__show_note'];writes=[h for h in hist if h.get('decision',{}).get('name')=='file_system__create_file' and 'result' in h]
     if not reads:d={'kind':'action','name':'simple_note__show_note','arguments':{'note_id':item['note_id'],'access_token':'fake'}}
     elif not writes:d={'kind':'action','name':'file_system__create_file','arguments':{'file_path':'~/backups/simple_note/'+item['title'].replace(' ','_')+'.md','content':f"body-{item['note_id']}",'access_token':'fake'}}
     else:d={'kind':'finish','result':{'ok':True}}
     return ModelResponse(json.dumps(d),raw={'usage':{'input_tokens':10,'output_tokens':10}})
   with tempfile.TemporaryDirectory() as temp,patch.object(m,'AppWorldBackend',Backend),patch.object(m,'OpenAIResponsesClient',Client),patch.dict('os.environ',{'OPENAI_API_KEY':'fake'}):
    base=Path(temp);r0=m.run_arm(World(),'no_experience',base/'base');r1=m.run_arm(World(),'experience',base/'guided')
    self.assertEqual([i['correct'] for i in r0['iterations']],[True]*5);self.assertEqual([i['correct'] for i in r1['iterations']],[True]*5)
    self.assertEqual(sum(i['failure_injected'] for i in r0['iterations']),1);self.assertEqual(sum(i['failure_injected'] for i in r1['iterations']),1)
    self.assertEqual(r0['non_null_experience_inputs'],0);self.assertEqual(r1['non_null_experience_inputs'],4)
    self.assertTrue(all('collection' not in p['inputs'] for p in prompts))
    self.assertTrue(all('underscores' in p['inputs']['task_instruction'] for p in prompts))
   sys.modules.pop('experiments.appworld_five_note_experience',None)

if __name__=='__main__':unittest.main()
