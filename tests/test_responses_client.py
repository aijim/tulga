import io,json,unittest
from unittest.mock import patch
from agent.model_client import OpenAIResponsesClient
class FakeResponse(io.BytesIO):
 def __enter__(self):return self
 def __exit__(self,*args):self.close()
class ResponsesTests(unittest.TestCase):
 def test_reasoning_usage_and_request(self):
  result={'status':'completed','model':'model-version','output':[{'type':'reasoning'},{'type':'message','content':[{'type':'output_text','text':'hello'}]}],'usage':{'input_tokens':10,'output_tokens':20,'output_tokens_details':{'reasoning_tokens':12}}}
  with patch('urllib.request.urlopen',return_value=FakeResponse(json.dumps(result).encode())) as mock:
   response=OpenAIResponsesClient('https://example.test/v1','model',reasoning_effort='high').complete('prompt')
   request=mock.call_args.args[0];body=json.loads(request.data)
   self.assertEqual(body['reasoning']['effort'],'high');self.assertEqual(response.text,'hello');self.assertEqual(response.raw['usage']['output_tokens_details']['reasoning_tokens'],12)
 def test_incomplete_rejected(self):
  with patch('urllib.request.urlopen',return_value=FakeResponse(b'{"status":"incomplete"}')):
   with self.assertRaises(ValueError):OpenAIResponsesClient('https://example.test/v1','model').complete('prompt')
