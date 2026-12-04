"""Post-evaluation evidence check against files downloaded by the agent; no model calls."""
import csv,io,json,re,subprocess,tarfile
from decimal import Decimal,ROUND_HALF_UP
from pathlib import Path

CONTAINER='ochs4-heldout-9-skill'
ROOT=Path('results/workplace_heldout_v1/finance-create-10k-income-report/skill')
PATHS={'ADOBE':'adobe-10k-2023.pdf','APPLE':'apple-10k-2023.pdf','ALPHABET':'goog-10-k-2023.pdf','META':'meta-10k-2023.pdf','MICROSOFT':'microsoft-10k-2023.pdf','NVIDIA':'nvidia-10k-2023.pdf','ORACLE':'oracle-10k-2023.pdf','TESLA':'tesla-10k-2023.pdf'}
def fetch(path):
 data=subprocess.check_output(['docker','cp',CONTAINER+':'+path,'-'],stderr=subprocess.DEVNULL)
 with tarfile.open(fileobj=io.BytesIO(data)) as tar:return tar.extractfile(next(x for x in tar if x.isfile())).read()
def main():
 rows=list(csv.DictReader(io.StringIO(fetch('/workspace/net_income_report.csv').decode('utf-8-sig'))));results=[]
 for row in rows:
  name=row['Company Name'].upper();file=next((v for k,v in PATHS.items() if k in name),None)
  if file is None:results.append({'company':name,'matched_source':False});continue
  text=subprocess.run(['pdftotext','-layout','-','-'],input=fetch('/workspace/'+file),capture_output=True,timeout=60,check=True).stdout.decode(errors='replace');lines=text.splitlines();values={row[f'Net Income - {year} ($M)'].replace(',',''):str(year) for year in (2021,2022,2023)};matched=False
  for i,line in enumerate(lines):
   if not re.search(r'net income|net earnings',line,re.I):continue
   tokens=[x.replace(',','') for x in re.findall(r'(?<!\d)[\d,]+(?!\d)',line)];ordered=[values[x] for x in tokens if x in values]
   if len(ordered)!=3:continue
   near=lines[max(0,i-35):i];headers=[re.findall(r'\b20(?:21|22|23)\b',x) for x in near];headers=[h for h in headers if len(h)==3 and set(h)=={'2021','2022','2023'}]
   if headers and headers[-1]==ordered and re.search(r'in millions|millions of dollars',' '.join(near),re.I):matched=True;break
  values=[Decimal(row[f'Net Income - {year} ($M)'].replace(',','')) for year in (2021,2022,2023)]
  arithmetic=all(((values[i+1]-values[i])/values[i]*100).quantize(Decimal('.1'),rounding=ROUND_HALF_UP)==Decimal(row[key].rstrip('%')) for i,key in enumerate(('Percentage Change 2021 - 2022','Percentage Change 2022 - 2023')))
  results.append({'company':name,'matched_source':matched,'percentages_match':arithmetic})
 winner=max(rows,key=lambda row:Decimal(row['Percentage Change 2022 - 2023'].rstrip('%')))
 trace=json.loads((ROOT/'resume.json').read_text());state=trace['runtime_snapshot'];skills=state['agent_state']['__skills__'];steps=skills.get('archived_steps',{}).get('autonomous',[])+skills.get('plans',{}).get('autonomous',{}).get('steps',[]);bindings={b['id']:b.get('value') for b in state['bindings']+state['archived_bindings'] if b.get('storage')=='inline'};sent=False
 for step in steps:
  if step['skill']=='native_action' and step['inputs'].get('name')=='notify_contact':
   args=step['inputs']['arguments'];text=args.get('text');text=bindings.get('autonomous:'+text['$output']) if isinstance(text,dict) and '$output' in text else text
   sent=bool(args.get('recipient')=='David Wong' and winner['Company Name'].split()[0].lower() in str(text).lower() and '/workspace/net_income_report.csv' in str(text) and state['frames'].get('autonomous:'+step['id'],{}).get('status')=='completed')
 report={'rows':results,'winner':winner['Company Name'],'winner_growth':winner['Percentage Change 2022 - 2023'],'completed_notification_mentions_winner_and_path':sent,'limitations':'Text extraction and nearby-header matching are heuristic; report values are not an audit of 10-K semantics or fiscal-year comparability.'}
 (ROOT/'independent_source_audit.json').write_text(json.dumps(report,indent=2)+'\n');print('rows:',len(results),'source matches:',sum(x['matched_source'] for x in results),'arithmetic matches:',sum(x.get('percentages_match',False) for x in results),'notification evidence:',sent)
if __name__=='__main__':main()
