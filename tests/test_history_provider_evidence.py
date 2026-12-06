import os
import socket
import time
import unittest
from copy import deepcopy
from unittest.mock import patch
import httpx
from experiments.history_provider_evidence import capture_provider_evidence, verify_provider_evidence, EvidenceError


class ProviderEvidenceTests(unittest.TestCase):
    def test_real_litellm_bridge_captures_provider_and_matches_converted_reply(self):
        from tau2.utils.llm_utils import generate
        from tau2.data_model.message import SystemMessage, UserMessage
        payload={'id':'resp_fixture','object':'response','created_at':int(time.time()),'status':'completed','model':'gpt-6.2-sol','service_tier':'default','output':[{'type':'message','id':'msg_fixture','role':'assistant','status':'completed','content':[{'type':'output_text','text':'Hello','annotations':[]}]}],'usage':{'input_tokens':23,'output_tokens':4,'total_tokens':27}}
        def fake_send(client,request,*args,**kwargs):
            self.assertEqual(str(request.url),'https://api.openai.com/v1/responses')
            body=request.read().decode()
            self.assertIn('default',body)
            return httpx.Response(200,json=payload,request=request)
        with patch.dict(os.environ,{'OPENAI_API_KEY':'fixture-only'}), patch.object(socket.socket,'connect',side_effect=OSError('offline')), patch.object(httpx.Client,'send',fake_send):
            with capture_provider_evidence() as evidence:
                reply=generate(model='openai/responses/gpt-6.2-sol',messages=[SystemMessage(role='system',content='system'),UserMessage(role='user',content='hello')],max_tokens=200,service_tier='default',num_retries=0)
        converted=reply.model_dump(mode='json',exclude_none=True)
        verified=verify_provider_evidence(evidence,converted)
        self.assertEqual(verified['service_tier'],'default')
        self.assertEqual(reply.content,'Hello')
        self.assertNotEqual(verified['id'],verified['bridge_result_id'])
        self.assertEqual(verified['bridge_result_id'],converted['raw_data']['id'])
        self.assertNotIn('authorization',str(verified).lower())
        for field,value in [('service_tier','priority'),('endpoint_host','example.org'),('id','wrong'),('bridge_result_id','wrong'),('model','other')]:
            bad=deepcopy(evidence);bad[0][field]=value
            with self.subTest(field=field),self.assertRaises(EvidenceError):verify_provider_evidence(bad,converted)
        bad=deepcopy(evidence);bad[0]['usage']['input_tokens']=24
        with self.assertRaises(EvidenceError):verify_provider_evidence(bad,converted)
        with self.assertRaises(EvidenceError):verify_provider_evidence([],converted)
        with self.assertRaises(EvidenceError):verify_provider_evidence(evidence*2,converted)
