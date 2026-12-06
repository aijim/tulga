import json,os,socket,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
import httpx
from tau2.data_model.message import UserMessage
import tau2.evaluator.evaluator_nl_assertions as nl
import tau2.evaluator.evaluator_communicate as communicate
from experiments.tau2_metered_evaluator import meter_evaluators
from experiments.accuracy_budget_ledger import BudgetLedger, BudgetExceeded
from experiments.controlled_recording import InferenceRecorder


class MeteredEvaluatorTests(unittest.TestCase):
    def test_official_evaluator_paths_keep_their_scoring_semantics(self):
        from tau2.data_model.semantic_communication import CommunicateScoring
        from tau2.data_model.message import AssistantMessage
        def send(client,request,*args,**kwargs):
            body=json.loads(request.read()); model=body['model']
            text=json.dumps({'results':[{'expectedOutcome':'fixture assertion','metExpectation':True,'reasoning':'fixture evidence'}]}) if model.startswith('gpt-5.4-mini') else json.dumps({'met':True,'reasoning':'fixture evidence'})
            payload={'id':'resp_'+model,'object':'response','created_at':int(time.time()),'status':'completed','model':model,'service_tier':'default','output':[{'type':'message','id':'msg_fixture','role':'assistant','status':'completed','content':[{'type':'output_text','text':text,'annotations':[]}]}],'usage':{'input_tokens':23,'output_tokens':4,'total_tokens':27}}
            return httpx.Response(200,json=payload,request=request)
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{'OPENAI_API_KEY':'fixture-only'}),patch.object(socket.socket,'connect',side_effect=OSError('offline')),patch.object(httpx.Client,'send',send):
            ledger=BudgetLedger(Path(d)/'ledger',5,5,'case');rec=InferenceRecorder(Path(d)/'records',ledger,'task','case')
            with meter_evaluators(rec,BudgetExceeded):
                a=nl.NLAssertionsEvaluator.evaluate_nl_assertions([AssistantMessage.text('fixture')],['fixture assertion'])
                b=communicate.CommunicateEvaluator.evaluate_communicate_info([AssistantMessage.text('fixture')],['fixture fact'],scoring=CommunicateScoring())
            self.assertTrue(a[0].met);self.assertTrue(b[0].met)
            self.assertEqual(len(json.loads((Path(d)/'records').read_text())),2)

    def test_both_original_model_paths_and_tier(self):
        def send(client,request,*args,**kwargs):
            self.assertEqual(request.url.host,'api.openai.com');body=json.loads(request.read());model=body['model']
            self.assertIn(model,('gpt-5.4-mini-2026-03-17','gpt-5.5'));self.assertEqual(body.get('service_tier'),'default')
            payload={'id':'resp_'+model,'object':'response','created_at':int(time.time()),'status':'completed','model':model,'service_tier':'default','output':[{'type':'message','id':'msg_fixture','role':'assistant','status':'completed','content':[{'type':'output_text','text':'{}','annotations':[]}]}],'usage':{'input_tokens':23,'output_tokens':4,'total_tokens':27}}
            return httpx.Response(200,json=payload,request=request)
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{'OPENAI_API_KEY':'fixture-only'}),patch.object(socket.socket,'connect',side_effect=OSError('offline')),patch.object(httpx.Client,'send',send):
            ledger=BudgetLedger(Path(d)/'ledger',5,5,'case');rec=InferenceRecorder(Path(d)/'records',ledger,'task','case')
            with meter_evaluators(rec,BudgetExceeded):
                a=nl.generate(model='gpt-5.4-mini-2026-03-17',messages=[UserMessage(role='user',content='fixture')],call_name='nl_assertions_eval',reasoning_effort='low')
                b=communicate.generate(model='gpt-5.5',messages=[UserMessage(role='user',content='fixture')],call_name='communicate_info_eval',reasoning_effort='low')
                with self.assertRaises(BudgetExceeded):nl.generate(model='unexpected',messages=[])
            self.assertEqual(a.content,'{}');self.assertEqual(b.content,'{}')
            entries=json.loads((Path(d)/'ledger').read_text());self.assertEqual(len(entries),2);self.assertTrue(all(e['status']=='settled' for e in entries))
            calls=json.loads((Path(d)/'records').read_text());self.assertTrue(all(c['purpose']=='official_evaluator' for c in calls));self.assertTrue(all(c['response_snapshot']['provider_response']['service_tier']=='default' for c in calls))
