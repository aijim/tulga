"""Execute one frozen workplace regression condition; preserve all outcomes."""
import argparse, json, os, subprocess, time
from pathlib import Path
from runtime.unified.redaction import redact

p=argparse.ArgumentParser()
p.add_argument('--manifest',required=True); p.add_argument('--task',required=True); p.add_argument('--condition',choices=['H','R','P'],required=True)
a=p.parse_args(); manifest=json.loads(Path(a.manifest).read_text()); spec=manifest['tasks'][a.task]
root=Path(manifest['result_root']); dest=root/'runs'/a.task/a.condition
if dest.exists(): raise SystemExit('run directory already exists; refusing overwrite')
dest.mkdir(parents=True,mode=0o700);os.chmod(dest,0o700)
container='tulga-reg-'+str(os.getpid()); env=os.environ.copy();env['LITELLM_API_KEY']=env['OPENAI_API_KEY'];env['DECRYPTION_KEY']='theagentcompany is all you need'
records=[]
def step(name,cmd,timeout=180,cwd=None,extra_env=None):
 start=time.monotonic()
 try:
  r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=timeout,cwd=cwd,env=extra_env or env)
  content=redact(r.stdout); code=r.returncode
 except subprocess.TimeoutExpired as e:
  content=redact((e.stdout or b'').decode(errors='replace') if isinstance(e.stdout,bytes) else (e.stdout or ''));code=124
 (dest/(name+'.log')).write_text(content);os.chmod(dest/(name+'.log'),0o600)
 records.append({'step':name,'returncode':code,'seconds':round(time.monotonic()-start,3)})
 return code
try:
 if step('container',['docker','run','-d','--name',container,'--network','host','--add-host','the-agent-company.com:127.0.0.1',spec['image_id'],'sleep','3600']):raise RuntimeError('container start failed')
 if step('npc_launcher',['docker','cp',str(root/'frozen_source/experiments/workplace_secure_npc_launcher.py'),container+':/npc/run_multi_npc.py']):raise RuntimeError('NPC launcher setup failed')
 if step('initialize',['docker','exec','-e','LITELLM_API_KEY','-e','LITELLM_BASE_URL='+manifest.get('simulator_base_url','https://api.openai.com/v1'),'-e','LITELLM_MODEL=openai/gpt-4.1-mini','-e','SERVER_HOSTNAME=127.0.0.1',container,'bash','/utils/init.sh']):raise RuntimeError('environment initialization failed')
 if step('permissions',['docker','exec',container,'sh','-c','chmod 700 /utils /npc && chown -R nobody:nogroup /workspace']):raise RuntimeError('workspace setup failed')
 runenv=env.copy();runenv['PYTHONPATH']=str(root/'frozen_source')
 step('agent',[manifest['python'],'-m','experiments.workplace_regression_driver','--container',container,'--task',a.task,'--condition',a.condition,'--output',str(dest),'--budget',str(manifest['agent_call_budget']),'--seconds',str(manifest['soft_deadline_seconds'])],timeout=520,cwd='/tmp',extra_env=runenv)
 trajectory=dest/'trajectory.json'
 if trajectory.exists():
  step('copy_trajectory',['docker','cp',str(trajectory),container+':/tmp/tulga_regression_trajectory.json'])
  step('evaluator',['docker','exec','-e','LITELLM_API_KEY','-e','LITELLM_BASE_URL='+manifest.get('simulator_base_url','https://api.openai.com/v1'),'-e','LITELLM_MODEL=openai/gpt-4.1-mini','-e','DECRYPTION_KEY',container,'python_default','/utils/eval.py','--trajectory_path','/tmp/tulga_regression_trajectory.json','--result_path','/tmp/tulga_regression_evaluation.json'])
  step('copy_evaluation',['docker','cp',container+':/tmp/tulga_regression_evaluation.json',str(dest/'official_evaluation.json')])
  for n,path in enumerate(spec.get('output_paths',[])):
   step('copy_output_'+str(n),['docker','cp',container+':'+path,str(dest/('output_'+str(n)))],timeout=30)
 else:records.append({'step':'evaluation','error':'agent trajectory unavailable'})
except Exception as exc:records.append({'step':'runner','error':type(exc).__name__+': '+redact(str(exc))})
finally:
 step('cleanup',['docker','rm','-f',container],timeout=30)
 (dest/'runner.json').write_text(json.dumps(records,indent=2));os.chmod(dest/'runner.json',0o600)
print(a.task,a.condition,'finished; see runner.json',flush=True)
