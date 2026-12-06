import io
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject, DictionaryObject
from tulga.adapters.workplace.docker_backend import DockerWorkspaceBackend
from tulga.adapters.workplace.pdf_edit import remove_pdf_pages


class PDFEditTests(unittest.TestCase):
 def source(self,with_form=False):
  writer=PdfWriter()
  for width in (100,200,300):writer.add_blank_page(width=width,height=100)
  writer.add_metadata({'/Title':'Source'})
  if with_form:writer._root_object.update({NameObject('/AcroForm'):DictionaryObject()})
  out=io.BytesIO();writer.write(out);return out.getvalue()
 def test_removal_produces_distinct_document_and_retains_page_order(self):
  source=self.source();result,meta=remove_pdf_pages(source,'[2]')
  self.assertEqual([float(p.mediabox.width) for p in PdfReader(io.BytesIO(source)).pages],[100,200,300])
  self.assertEqual([float(p.mediabox.width) for p in PdfReader(io.BytesIO(result)).pages],[100,300])
  self.assertEqual(PdfReader(io.BytesIO(result)).metadata.title,'Source')
  self.assertEqual(meta['removed_pages'],[2]);self.assertIn('not guaranteed',meta['fidelity'])
 def test_invalid_or_unsupported_inputs(self):
  for value in ('[]','[0]','[2,2]','[4]','[1,2,3]'):
   with self.assertRaises(ValueError):remove_pdf_pages(self.source(),value)
  # AcroForm dictionaries can be empty; presence still matters.
  with self.assertRaises(ValueError):remove_pdf_pages(self.source(True),'[1]')
 def test_broker_transfers_to_distinct_new_path(self):
  with patch('tulga.adapters.workplace.docker_backend.subprocess.run',side_effect=[SimpleNamespace(returncode=0,stdout=self.source()),SimpleNamespace(returncode=0)]) as run:
   result=DockerWorkspaceBackend('container').execute('remove_pdf_pages',{'path':'/workspace/source.pdf','output_path':'/workspace/new.pdf','pages_json':'[2]'},'e')
  self.assertEqual(result['value']['remaining_pages'],2);self.assertEqual(len(PdfReader(io.BytesIO(run.call_args_list[1].kwargs['input'])).pages),2)
  with self.assertRaises(ValueError):DockerWorkspaceBackend('c').validate('remove_pdf_pages',{'path':'/workspace/a.pdf','output_path':'/workspace/a.pdf','pages_json':'[1]'})
