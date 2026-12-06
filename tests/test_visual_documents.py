import base64
import json
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tulga.adapters.workplace.visual_documents import VisualDocumentBackend
from tulga.agent.model_client import ModelResponse

PNG=b'\x89PNG\r\n\x1a\n'+b'controlled-image'
PDF=b'%PDF-1.4\nexample'

class Client:
 model='test';reasoning_effort='medium'
 def complete_with_images(self,prompt,images):
  self.prompt=prompt;self.images=images
  return ModelResponse('visible text',10,5,0.1,{'usage':{'output_tokens_details':{'reasoning_tokens':2}}})

class VisualDocumentsTests(unittest.TestCase):
 def test_exact_artifact_restore_and_vision(self):
  with tempfile.TemporaryDirectory() as directory:
   client=Client();b=VisualDocumentBackend('sandbox',directory,client)
   fake_pdf=SimpleNamespace(returncode=0,stdout=json.dumps({'base64':base64.b64encode(PDF).decode()}),stderr='')
   fake_image=SimpleNamespace(returncode=0,stdout=PNG,stderr=b'')
   with patch('tulga.adapters.workplace.visual_documents.subprocess.run',side_effect=[fake_pdf,fake_image]):
    result=b.execute('render_pdf_pages',{'path':'/workspace/a.pdf','pages_json':'[1]'},'e1')['value']
   b=VisualDocumentBackend('sandbox',directory,client)
   self.assertEqual(base64.b64decode(b.store.get(result['source_pdf'])['data_base64']),PDF)
   ref=result['pages'][0]['artifact_ref']
   out=b.execute('interpret_visual_content',{'pages_json':json.dumps([ref]),'requirement':'Read marks'},'e2')
   self.assertEqual(out['value']['interpretation'],'visible text');self.assertEqual(client.images,[PNG]);self.assertEqual(b.calls[0]['reasoning_tokens'],2)
 def test_invalid_and_budget_rejected_before_model(self):
  with tempfile.TemporaryDirectory() as directory:
   client=Client();b=VisualDocumentBackend('sandbox',directory,client,lambda:(_ for _ in ()).throw(ValueError('budget exhausted')))
   with self.assertRaises(ValueError):b.validate('render_pdf_pages',{'path':'/workspace/a.pdf','pages_json':'[1,2,3,4,5]'})
   ref,_=b.store.put({'mime_type':'image/png','data_base64':base64.b64encode(PNG).decode()})
   with self.assertRaisesRegex(ValueError,'budget'):b.execute('interpret_visual_content',{'pages_json':json.dumps([ref]),'requirement':'Read'},'e')
   self.assertFalse(hasattr(client,'images'));self.assertIn('budget exhausted',b.calls[0]['error'])

 def test_corrupt_artifact_cannot_reach_model(self):
  from pathlib import Path
  with tempfile.TemporaryDirectory() as directory:
   client=Client();b=VisualDocumentBackend('sandbox',directory,client)
   ref,_=b.store.put({'mime_type':'image/png','data_base64':base64.b64encode(PNG).decode()})
   (Path(directory)/(ref[7:]+'.json')).write_text('corrupt')
   with self.assertRaisesRegex(ValueError,'integrity'):
    b.execute('interpret_visual_content',{'pages_json':json.dumps([ref]),'requirement':'Read'},'e')
   self.assertFalse(hasattr(client,'images'))

 def test_broker_binds_exact_page_result(self):
  from tulga.runtime.unified import TaskRuntime
  from tulga.adapters.workplace.broker import WorkplaceBroker
  with tempfile.TemporaryDirectory() as directory:
   runtime=TaskRuntime();runtime.create_task('Read document',task_id='r')
   backend=VisualDocumentBackend('sandbox',directory,Client());broker=WorkplaceBroker(runtime,backend)
   fake_pdf=SimpleNamespace(returncode=0,stdout=json.dumps({'base64':base64.b64encode(PDF).decode()}),stderr='')
   fake_image=SimpleNamespace(returncode=0,stdout=PNG,stderr=b'')
   with patch('tulga.adapters.workplace.visual_documents.subprocess.run',side_effect=[fake_pdf,fake_image]):
    result=broker.submit('r','render_pdf_pages',{'path':'/workspace/a.pdf','pages_json':'[1]'})
   pending=runtime.agent_state['__skills__']['pending'][result['request']['id']]
   binding=runtime.retrieve_binding('r',pending['binding'])
   self.assertEqual(binding.value['pages'][0]['page'],1);self.assertEqual(pending['status'],'completed')
   self.assertEqual(runtime.frames['r'].status,'active')
   self.assertTrue(binding.provenance)
