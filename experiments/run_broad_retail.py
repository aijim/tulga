"""Frozen matched A0/A1.1 Sol held-out pilot; isolated processes."""
import concurrent.futures,json,os,subprocess
from pathlib import Path
ROOT=Path('/home/shui/OCHS4');DEST=ROOT/'results/broad_retail';RUNNER=ROOT/'results/frozen_a1_1/runner.py'
def run(arch,task):
 out=DEST/f'{arch}_{task}.json';cmd=[str(ROOT/'.venv/bin/python'),str(RUNNER),'--arch',arch,'--model','gpt-6.2-sol','--effort','medium','--task',task,'--output',str(out)]
 if out.exists():return 'existing '+out.name
 env=os.environ.copy();env['PYTHONPATH']=str(ROOT/'results/frozen_a1_1/source');p=subprocess.run(cmd,cwd='/tmp',env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
 if p.returncode:(DEST/(out.stem+'.runner_error.log')).write_text(p.stdout)
 return out.name+': '+str(p.returncode)
def main():
 DEST.mkdir(parents=True,exist_ok=True);ids=json.loads((ROOT/'results/frozen_a1_1/selection.json').read_text())['ids']
 with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
  jobs=[pool.submit(run,a,t) for t in ids for a in ('A0','A1')]
  for job in concurrent.futures.as_completed(jobs):print(job.result(),flush=True)
if __name__=='__main__':main()
