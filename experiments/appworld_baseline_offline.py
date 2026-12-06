import os,json,sys,socket,tempfile
from unittest.mock import patch
os.environ['OPENAI_API_KEY']='fixture-only'
socket.socket.connect=lambda *a,**k: (_ for _ in ()).throw(OSError('offline'))
from agent.model_client import OpenAIResponsesClient,ModelResponse
from experiments.performance_appworld_runner import main
from appworld import AppWorld
from adapters.appworld.backend import AppWorldBackend
calls=[]
def fake(self,prompt):
 calls.append(prompt)
 if len(calls)==1: decision={'kind':'tool','name':'api_docs__show_app_descriptions','arguments':{'arguments_json':'{}'}}
 elif len(calls)==2: decision={'kind':'respond','text':'done'}
 elif len(calls)==3:
  assert 'AppWorld task is still active' in prompt
  decision={'kind':'tool','name':'supervisor__complete_task','arguments':{'arguments_json':'{}'}}
 else: decision={'kind':'respond','text':'done'}
 text=json.dumps(decision)
 return ModelResponse(text,100,10,0.1,{'service_tier':'default','usage':{'input_tokens':100,'output_tokens':10}})
for condition in ('R','H'):
 calls.clear()
 with tempfile.TemporaryDirectory() as tmp,patch.object(OpenAIResponsesClient,'complete',fake),patch.object(sys,'argv',['probe','--task','50e1ac9_1','--condition',condition,'--output-dir',tmp,'--ledger',tmp+'/ledger','--batch-budget','13.5','--run-budget','8']):
  main();result=json.load(open(tmp+'/50e1ac9_1_'+condition+'.json'));records=json.load(open(tmp+'/50e1ac9_1_'+condition+'_inferences.json'));ledger=json.load(open(tmp+'/ledger'));assert result['status']=='completed' and result['world_completed'] and len(records)==4 and all(x['status']=='completed' for x in records) and len(ledger)==4 and result['world_interactions']>=2;print(condition,'offline appworld runner, completion enforcement and official evaluator passed')
with AppWorld(task_id='0d8a4ee_1',experiment_name='tulga-offline-failure-test',max_interactions=5) as world:
 result=AppWorldBackend(world).execute('venmo__show_profile',{'arguments_json':'{"access_token":"invalid"}'},'offline-test')
 assert result['status']=='failed' and result['error'].startswith('Execution failed. Traceback:')
 print('official AppWorld API failure correctly reported as failed')
