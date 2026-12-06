"""Bounded, conservative edits to supported XLSX workbooks; not a lossless editor."""
import io,json,zipfile,re,math
from openpyxl import load_workbook
from openpyxl.utils.cell import coordinate_from_string
from openpyxl.cell.cell import MergedCell

def edit_workbook(source,changes_json):
 if not isinstance(source,bytes) or len(source)>10_000_000:raise ValueError('invalid workbook size')
 changes=json.loads(changes_json)
 if not isinstance(changes,list) or not 1<=len(changes)<=1000:raise ValueError('one to 1000 changes required')
 seen=set()
 for change in changes:
  if not isinstance(change,dict) or set(change)!={'sheet','cell','value'} or not isinstance(change['sheet'],str) or not isinstance(change['cell'],str):raise ValueError('each change requires sheet, cell and value')
  if type(change['value']) not in (str,int,float,bool,type(None)):raise ValueError('cell value must be a scalar')
  if type(change['value']) is float and not math.isfinite(change['value']):raise ValueError('cell value must be finite')
  if not re.fullmatch(r'[A-Za-z]{1,3}[1-9][0-9]{0,6}',change['cell']):raise ValueError('invalid cell coordinate')
  coordinate_from_string(change['cell']);key=(change['sheet'],change['cell'].upper())
  if key in seen:raise ValueError('duplicate cell change')
  seen.add(key)
 with zipfile.ZipFile(io.BytesIO(source)) as z:
  entries=z.infolist()
  if len(entries)>10000 or sum(x.file_size for x in entries)>50_000_000:raise ValueError('workbook expanded size exceeds limit')
  unsupported=('xl/drawings/','xl/vbaProject','xl/externalLinks/','xl/pivotTables/','xl/embeddings/','xl/activeX/','xl/ctrlProps/','xl/threadedComments/','customXml/')
  if any(x.filename.startswith(unsupported) for x in entries):raise ValueError('workbook contains unsupported features; preservation cannot be guaranteed')
 book=load_workbook(io.BytesIO(source),data_only=False,keep_links=True)
 try:
  for change in changes:
   if change['sheet'] not in book.sheetnames:raise ValueError('sheet not found')
   sheet=book[change['sheet']]
   if sheet.protection.sheet:raise ValueError('protected sheet cannot be modified')
   cell=sheet[change['cell']]
   if isinstance(cell,MergedCell):raise ValueError('cannot edit a non-anchor merged cell')
   cell.value=change['value']
  out=io.BytesIO();book.save(out);result=out.getvalue()
  if len(result)>10_000_000:raise ValueError('modified workbook too large')
  return result,{'changes':len(changes),'sheets':book.sheetnames,'preservation':'supported workbook features only; formulas are not recalculated'}
 finally:book.close()
