"""Run frozen JSON-vs-Python representation experiments."""
import concurrent.futures,os,subprocess
from pathlib import Path
ROOT=Path('/home/shui/OCHS4');base=ROOT/'results/python_context_comparison';runner=base/'runner.py'
def job(condition,task):
 out=base/f'{condition}_{task}.json'
 if out.exists():return 'existing '+out.name
 env=os.environ.copy();env['PYTHONPATH']=str(base/'source');cmd=[str(ROOT/'.venv/bin/python'),str(runner),'--condition',condition,'--task',str(task),'--output',str(out)];p=subprocess.run(cmd,env=env,cwd='/tmp',stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
 if p.returncode:(base/(out.stem+'.runner_error.log')).write_text(p.stdout)
 return out.name+' exit '+str(p.returncode)
def main():
 with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
  jobs=[pool.submit(job,c,t) for c in ('J','P') for t in range(5)]
  for f in concurrent.futures.as_completed(jobs):print(f.result(),flush=True)
if __name__=='__main__':main()
