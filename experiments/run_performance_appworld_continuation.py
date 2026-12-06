"""Run approved AppWorld tasks with frozen isolated experiment code."""
import argparse,hashlib,json,os,subprocess,sys
from pathlib import Path

def main():
 p=argparse.ArgumentParser();p.add_argument('--manifest',required=True);a=p.parse_args();m=json.loads(Path(a.manifest).read_text());root=Path(m['root']);source=root/m['frozen_source'];aw=Path(m['appworld_root']);out=root/m['output']
 for f,h in m['source_sha256'].items():
  if hashlib.sha256((source/f).read_bytes()).hexdigest()!=h:raise SystemExit('frozen source checksum mismatch')
 if hashlib.sha256(Path(__file__).read_bytes()).hexdigest()!=m['launcher_sha256']:raise SystemExit('launcher checksum mismatch')
 for t in m['tasks']:
  spec=json.loads((aw/'data/tasks'/t['id']/'specs.json').read_text());h=hashlib.sha256(spec['instruction'].encode()).hexdigest()
  if h!=t['visible_instruction_sha256']:raise SystemExit('task definition mismatch')
 out.mkdir(parents=True,mode=0o700,exist_ok=True);env=os.environ.copy();env.update(APPWORLD_ROOT=str(aw),PYTHONPATH=str(source),OPENAI_BASE_URL='https://api.openai.com/v1')
 if not env.get('OPENAI_API_KEY'):raise SystemExit('credential unavailable')
 check=subprocess.run([sys.executable,'-c','import experiments.performance_appworld_runner as p;print(p.__file__)'],cwd='/tmp',env=env,capture_output=True,text=True,timeout=40)
 if check.returncode or Path(check.stdout.strip()).resolve()!=(source/'experiments/performance_appworld_runner.py').resolve():raise SystemExit('candidate import verification failed')
 for task,condition in m['order']:
  result=out/(task+'_'+condition+'.json');inf=out/(task+'_'+condition+'_inferences.json');log=out/(task+'_'+condition+'_launcher.log')
  if result.exists() or inf.exists() or log.exists():raise SystemExit('existing task evidence; refusing overwrite')
  ledger=root/(m['history_ledger'] if condition=='H' else m['tulga_ledger']);batch=str(m['history_batch_reservation_usd'] if condition=='H' else m['tulga_batch_reservation_usd'])
  cmd=[sys.executable,'-m','experiments.performance_appworld_runner','--task',task,'--condition',condition,'--output-dir',str(out),'--ledger',str(ledger),'--batch-budget',batch,'--run-budget',str(m['per_run_reservation_usd'])]
  print('AppWorld',task,condition,'started',flush=True)
  try:
   with log.open('x') as stream:
    os.chmod(log,0o600);r=subprocess.run(cmd,cwd='/tmp',env=env,stdout=stream,stderr=subprocess.STDOUT,timeout=1200)
  except subprocess.TimeoutExpired:print('AppWorld',task,condition,'host timeout; evidence retained',flush=True);return 2
  if r.returncode or not result.exists():print('AppWorld',task,condition,'guard or runner stopped; evidence retained',flush=True);return 2
  data=json.loads(result.read_text());score=(data.get('official_evaluation') or {}).get('success')
  if data.get('status') in ('guard_stopped','error') or score is None:print('AppWorld',task,condition,'evaluator or recording failed; stopping',flush=True);return 2
  print('AppWorld',task,condition,'official success',score,flush=True)
 return 0
if __name__=='__main__':raise SystemExit(main())
