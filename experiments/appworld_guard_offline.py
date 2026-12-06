import os,json,sys,socket,tempfile
from unittest.mock import patch
os.environ['OPENAI_API_KEY']='fixture-only'
socket.socket.connect=lambda *a,**k: (_ for _ in ()).throw(OSError('offline'))
from agent.model_client import OpenAIResponsesClient,ModelResponse
from experiments.performance_appworld_runner import main
def fake(self,prompt):return ModelResponse('{"kind":"respond","text":"done"}',100,10,0.1,{'usage':{'input_tokens':100,'output_tokens':10}})
with tempfile.TemporaryDirectory() as tmp,patch.object(OpenAIResponsesClient,'complete',fake),patch.object(sys,'argv',['probe','--task','50e1ac9_1','--condition','R','--output-dir',tmp,'--ledger',tmp+'/ledger','--batch-budget','40','--run-budget','8']):
 try:main()
 except SystemExit as e:assert e.code==2
 else:raise AssertionError('guard did not stop')
 result=json.load(open(tmp+'/50e1ac9_1_R.json'));ledger=json.load(open(tmp+'/ledger'));assert result['status']=='guard_stopped' and ledger[-1]['status']=='outstanding' and result['official_evaluation'] is None;print('offline appworld missing-tier guard retained reservation and stopped')
