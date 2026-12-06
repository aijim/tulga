import io,json,unittest,zipfile
from copy import copy
from types import SimpleNamespace
from unittest.mock import patch
from openpyxl import Workbook,load_workbook
from openpyxl.styles import Font,PatternFill
from tulga.adapters.workplace.workbook_edit import edit_workbook
from tulga.adapters.workplace.docker_backend import DockerWorkspaceBackend

class WorkbookModificationTests(unittest.TestCase):
 def source(self):
  w=Workbook();s=w.active;s.title='data';s['A1']='Original';s['A1'].font=Font(bold=True);s['A1'].fill=PatternFill('solid',fgColor='FFFF00');s['B2']='=SUM(1,2)';s['C3']='x';s.merge_cells('D1:E1');w.create_sheet('other')['A1']='untouched'
  out=io.BytesIO();w.save(out);w.close();return out.getvalue()
 def test_explicit_edit_preserves_sheet_formulas_and_basic_styles(self):
  source=self.source();out,metadata=edit_workbook(source,json.dumps([{'sheet':'data','cell':'C3','value':0}]))
  a=load_workbook(io.BytesIO(source),data_only=False);b=load_workbook(io.BytesIO(out),data_only=False)
  self.assertEqual(a['data']['C3'].value,'x');self.assertEqual(b['data']['C3'].value,0);self.assertEqual(b.sheetnames,['data','other'])
  self.assertEqual(b['data']['B2'].value,'=SUM(1,2)');self.assertEqual(copy(b['data']['A1'].font),copy(a['data']['A1'].font));self.assertEqual(copy(b['data']['A1'].fill),copy(a['data']['A1'].fill))
  self.assertEqual(str(b['data'].merged_cells),'D1:E1');self.assertEqual(b['other']['A1'].value,'untouched');self.assertEqual(metadata['changes'],1)
  a.close();b.close()
 def test_invalid_or_unsafe_edits_are_rejected(self):
  for edits in ([{'sheet':'data','cell':'C3','value':0},{'sheet':'data','cell':'c3','value':1}], [{'sheet':'missing','cell':'A1','value':1}], [{'sheet':'data','cell':'E1','value':1}], [{'sheet':'data','cell':'$A$1','value':1}], [{'sheet':'data','cell':'A1','value':float('nan')} ]):
   with self.assertRaises((ValueError,TypeError)):edit_workbook(self.source(),json.dumps(edits))
  b=DockerWorkspaceBackend('container')
  for source,target in [('/workspace/a.xlsx','/workspace/a.xlsx'),('/workspace/a.xlsx','/workspace/../x.xlsx'),('/workspace/a.xlsm','/workspace/b.xlsx')]:
   with self.assertRaises(ValueError):b.validate('modify_workbook',{'path':source,'output_path':target,'changes_json':'[]'})
 def test_unsupported_embedded_features_are_rejected(self):
  source=io.BytesIO(self.source())
  with zipfile.ZipFile(source,'a') as z:z.writestr('xl/drawings/drawing1.xml','<drawing/>')
  with self.assertRaisesRegex(ValueError,'unsupported features'):edit_workbook(source.getvalue(),json.dumps([{'sheet':'data','cell':'C3','value':0}]))
 def test_broker_transfers_modified_workbook_to_distinct_new_file(self):
  source=self.source()
  with patch('tulga.adapters.workplace.docker_backend.subprocess.run',side_effect=[SimpleNamespace(returncode=0,stdout=source),SimpleNamespace(returncode=0)]) as run:
   result=DockerWorkspaceBackend('container').execute('modify_workbook',{'path':'/workspace/source.xlsx','output_path':'/workspace/result.xlsx','changes_json':json.dumps([{'sheet':'data','cell':'C3','value':0}])},'edit-1')
  self.assertEqual(result['status'],'completed')
  self.assertIn("p.open('xb')",run.call_args_list[1].args[0][-2])
  output=load_workbook(io.BytesIO(run.call_args_list[1].kwargs['input']),data_only=False)
  self.assertEqual(output['data']['C3'].value,0)
  self.assertEqual(output['data']['B2'].value,'=SUM(1,2)')
  output.close()
