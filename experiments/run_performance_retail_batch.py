"""Run predeclared tau2 evaluations sequentially against a frozen candidate."""
import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path


def main():
    p=argparse.ArgumentParser();p.add_argument('--manifest',required=True);args=p.parse_args()
    manifest=json.loads(Path(args.manifest).read_text());root=Path(manifest['root']);source=root/manifest['frozen_source']
    for name,expected in manifest['source_sha256'].items():
        if hashlib.sha256((source/name).read_bytes()).hexdigest()!=expected:raise SystemExit('source checksum mismatch')
    if hashlib.sha256(Path(__file__).read_bytes()).hexdigest()!=manifest['launcher_sha256']:raise SystemExit('launcher checksum mismatch')
    out=root/manifest['output'];out.mkdir(mode=0o700,parents=True,exist_ok=True);os.chmod(out,0o700)
    env=os.environ.copy();env.update(PYTHONPATH=str(source),TULGA_EXECUTABLE_COMMIT='795278a',TULGA_MAX_PROMPT_BYTES='1000000',OPENAI_BASE_URL='https://api.openai.com/v1',TULGA_EXPERIMENT_LEDGER=str(root/manifest['ledger']))
    if not env.get('OPENAI_API_KEY'):raise SystemExit('credential unavailable')
    check=subprocess.run([sys.executable,'-c','import experiments.controlled_tau2_smoke as s;print(s.__file__)'],cwd='/tmp',env=env,capture_output=True,text=True,timeout=30)
    if check.returncode or Path(check.stdout.strip()).resolve()!=(source/'experiments/controlled_tau2_smoke.py').resolve():raise SystemExit('candidate import verification failed')
    for task in manifest['tasks']:
        result=out/(task+'_full_history.json');inferences=out/(task+'_full_history_inferences.json');log=out/(task+'_launcher.log')
        if result.exists() or inferences.exists() or log.exists():raise SystemExit('existing task evidence; refusing overwrite')
        cmd=[sys.executable,'-m','experiments.controlled_tau2_smoke','--task',task,'--condition','full_history','--output-dir',str(out),'--batch-budget','30','--run-budget','4']
        print('retail task',task,'started',flush=True)
        try:
            with log.open('x') as stream:
                os.chmod(log,0o600)
                run=subprocess.run(cmd,cwd='/tmp',env=env,stdout=stream,stderr=subprocess.STDOUT,timeout=900)
            code=run.returncode
        except subprocess.TimeoutExpired:
            print('retail task',task,'host timeout; partial evidence retained',flush=True);return 2
        if code or not result.exists():
            print('retail task',task,'runner stopped; partial evidence retained',flush=True);return 2
        record=json.loads(result.read_text())
        if record.get('error') or record.get('official_reward') is None:
            print('retail task',task,'setup, evaluator or recording failure; stopping',flush=True);return 2
        print('retail task',task,'official reward',record['official_reward'],flush=True)
    return 0

if __name__=='__main__':raise SystemExit(main())
