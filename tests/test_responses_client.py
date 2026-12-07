import json
import unittest
from unittest.mock import MagicMock,patch

from agent.model_client import OpenAICompatibleClient,OpenAIResponsesClient


class ResponsesTests(unittest.TestCase):
 def test_reasoning_usage_and_request(self):
  result={'status':'completed','model':'model-version','output':[{'type':'reasoning'},{'type':'message','content':[{'type':'output_text','text':'hello'}]}],'usage':{'input_tokens':10,'output_tokens':20,'output_tokens_details':{'reasoning_tokens':12}}}
  sdk=MagicMock();sdk.responses.create.return_value.model_dump.return_value=result
  with patch('agent.model_client.OpenAI',return_value=sdk) as factory:
   response=OpenAIResponsesClient('https://example.test/v1','model',api_key='test-key',reasoning_effort='high').complete('prompt')
  body=sdk.responses.create.call_args.kwargs
  self.assertEqual(body['reasoning']['effort'],'high');self.assertEqual(body['input'],'prompt');self.assertEqual(response.text,'hello')
  self.assertEqual(response.raw['usage']['output_tokens_details']['reasoning_tokens'],12);self.assertEqual(factory.call_args.kwargs['max_retries'],0)

 def test_incomplete_rejected(self):
  sdk=MagicMock();sdk.responses.create.return_value.model_dump.return_value={'status':'incomplete'}
  with patch('agent.model_client.OpenAI',return_value=sdk):
   with self.assertRaises(ValueError):OpenAIResponsesClient('https://example.test/v1','model').complete('prompt')

 def test_commentary_is_not_combined_with_final_decision(self):
  sdk=MagicMock();sdk.responses.create.return_value.model_dump.return_value={
   'status':'completed','output':[
    {'type':'message','phase':'commentary','content':[{'type':'output_text','text':'{"kind":"tool","name":"first"}'}]},
    {'type':'message','phase':'final_answer','content':[{'type':'output_text','text':'{"kind":"respond","text":"done"}'}]}]}
  with patch('agent.model_client.OpenAI',return_value=sdk):
   reply=OpenAIResponsesClient('https://example.test/v1','model').complete('prompt')
  self.assertEqual(json.loads(reply.text),{'kind':'respond','text':'done'})
  self.assertEqual(reply.raw['output'][0]['phase'],'commentary')

 def test_commentary_only_is_not_a_final_response(self):
  sdk=MagicMock();sdk.responses.create.return_value.model_dump.return_value={
   'status':'completed','output':[{'type':'message','phase':'commentary','content':[{'type':'output_text','text':'not final'}]}]}
  with patch('agent.model_client.OpenAI',return_value=sdk):
   with self.assertRaises(ValueError):OpenAIResponsesClient('https://example.test/v1','model').complete('prompt')

 def test_images_and_chat_preserve_request_shape(self):
  sdk=MagicMock();sdk.responses.create.return_value.model_dump.return_value={'status':'completed','output':[{'type':'message','content':[{'type':'output_text','text':'ok'}]}]}
  sdk.chat.completions.create.return_value.model_dump.return_value={'choices':[{'message':{'content':'ok'}}],'usage':{'prompt_tokens':3,'completion_tokens':2}}
  with patch('agent.model_client.OpenAI',return_value=sdk):
   result=OpenAIResponsesClient('https://example.test/v1','model',api_key='test').complete_with_images('see',[b'\x89PNG\r\n\x1a\nimage'])
   chat=OpenAICompatibleClient('https://example.test/v1','model',api_key='test',temperature=0.3).complete('hello')
  self.assertEqual(result.text,'ok');parts=sdk.responses.create.call_args.kwargs['input'][0]['content']
  self.assertEqual(parts[0],{'type':'input_text','text':'see'});self.assertTrue(parts[1]['image_url'].startswith('data:image/png;base64,'));self.assertEqual(parts[1]['detail'],'auto')
  self.assertEqual(sdk.chat.completions.create.call_args.kwargs['temperature'],0.3);self.assertEqual((chat.input_tokens,chat.output_tokens),(3,2))

 def test_keyless_provider_omits_authorization_header(self):
  import httpx2
  from openai import OpenAI
  seen={}
  def handler(req):
   seen['authorization']='authorization' in req.headers;seen['body']=json.loads(req.content)
   return httpx2.Response(200,json={'id':'r','object':'response','created_at':1,'model':'m','status':'completed','output':[{'id':'m','type':'message','status':'completed','role':'assistant','content':[{'type':'output_text','text':'ok','annotations':[]}]}],'usage':{'input_tokens':1,'output_tokens':1,'total_tokens':2}})
  sdk=OpenAI(api_key='placeholder',base_url='https://example.test/v1',http_client=httpx2.Client(transport=httpx2.MockTransport(handler)),max_retries=0)
  with patch('agent.model_client.OpenAI',return_value=sdk):result=OpenAIResponsesClient('https://example.test/v1','m').complete('test')
  self.assertFalse(seen['authorization']);self.assertEqual(seen['body']['input'],'test');self.assertEqual(result.text,'ok')
