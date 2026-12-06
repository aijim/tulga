import os,json,sys,socket,tempfile
from unittest.mock import patch
from types import SimpleNamespace
os.environ['OPENAI_API_KEY']='fixture-only';socket.socket.connect=lambda *a,**k: (_ for _ in ()).throw(OSError('offline'))
from agent.model_client import OpenAIResponsesClient,ModelResponse
from appworld import AppWorld
from experiments.performance_appworld_runner import main
def fake(self,prompt):return ModelResponse('{"kind":"respond","text":"done"}',100,10,0.1,{'service_tier':'default','usage':{'input_tokens':100,'output_tokens':10}})
def evaluate(self):
 try:socket.socket(socket.AF_INET).connect(('127.0.0.1',443))
 except OSError:pass
 return SimpleNamespace(to_dict=lambda:{'success':False})
with tempfile.TemporaryDirectory() as tmp,patch.object(OpenAIResponsesClient,'complete',fake),patch.object(AppWorld,'evaluate',evaluate),patch.object(sys,'argv',['probe','--task','50e1ac9_1','--condition','R','--output-dir',tmp,'--ledger',tmp+'/ledger','--batch-budget','40','--run-budget','8']):
 try:main()
 except SystemExit as e:assert e.code==2
 else:raise AssertionError('failed to stop')
 result=json.load(open(tmp+'/50e1ac9_1_R.json'));assert result['status']=='error' and result['official_evaluation'] is None;print('offline swallowed evaluator network attempt detected and result rejected')
