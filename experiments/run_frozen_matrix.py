"""Run the frozen A0/A1 matrix as isolated subprocesses; never overwrite records."""
import concurrent.futures,os,subprocess
from pathlib import Path
ROOT=Path('/home/shui/OCHS4');DEST=ROOT/'results/frozen_matrix_matched';RUNNER=ROOT/'results/frozen_a1/runner.py'
MODELS={'mini':('gpt-4.1-mini',None),'sol':('gpt-6.2-sol','medium'),'astra':('gpt-6.2-astra','high')}
def job(arch,label,task):
 model,effort=MODELS[label];out=DEST/f'{arch}_{label}_{task}.json'
 if out.exists() or (arch,label,task)==('A0','sol',0) and (DEST/'A0_sol_0_bridge.json').exists():return f'skipped {out.name}'
 command=[str(ROOT/'.venv/bin/python'),str(RUNNER),'--arch',arch,'--model',model,'--task',str(task),'--output',str(out)]
 if effort:command+=['--effort',effort]
 env=os.environ.copy();env['PYTHONPATH']=str(ROOT/'results/frozen_a1/source')
 p=subprocess.run(command,cwd='/tmp',env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
 if p.returncode:(DEST/(out.stem+'.runner_error.log')).write_text(p.stdout)
 return f'{out.name}: exit {p.returncode}'
def main():
 DEST.mkdir(parents=True,exist_ok=True)
 with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
  futures=[pool.submit(job,a,m,t) for a in ('A0','A1') for m in MODELS for t in range(5)]
  for f in concurrent.futures.as_completed(futures):print(f.result(),flush=True)
if __name__=='__main__':main()
