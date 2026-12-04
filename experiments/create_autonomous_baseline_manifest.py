"""Produce a shareable manifest without copying raw prompts, payloads or credentials."""
import hashlib,json
from pathlib import Path

BASE=Path('results/workplace_autonomous_comparison')
BASELINE_COMMIT='03da562c40bee316ad24f5d0d590398dd104ea1b'
def digest(path):
    return 'sha256:'+hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None

def main():
    metrics=json.loads(Path('results/workplace_autonomous_metrics.json').read_text())
    locations={'history':BASE/'history','reactive':BASE/'reactive','configured':BASE/'configured','skill':BASE/'skill',
               'pilot_v1':Path('results/workplace_autonomous_hr_v1'),'pilot_v2':Path('results/workplace_autonomous_hr_v2'),
               'interviewer':Path('results/workplace_autonomous_interviewer_v1')}
    rows=[]
    for entry in metrics:
        mode=entry['mode'];root=locations[mode];source=BASE/'source_manifest.sha256' if mode in ('history','reactive','configured','skill') else root/'source_manifest.sha256'
        files=('evaluation.json','trace.json','start.json','resume.json','independent_check.json','observed_result.txt')
        rows.append({'condition':mode,'task':'hr-pick-interviewer-2' if mode=='interviewer' else 'hr-collect-feedbacks',
                     'model':'gpt-6.2-sol','reasoning_effort':'medium','budget':18,'official_score':entry['score'],
                     'agent_calls':entry['calls'],'input_tokens':entry['input'],'output_tokens':entry['output'],
                     'reported_reasoning_tokens':entry['reasoning'],'missing_usage_records':entry['missing_usage'],
                     'host_setup_calls':entry['setup'],'elapsed_seconds':entry['latency'],
                     'source_manifest_hash':digest(source),'evidence_hashes':{name:digest(root/name) for name in files if (root/name).exists()}})
    payload={'schema_version':1,'baseline_commit':BASELINE_COMMIT,
             'benchmark_commit':'98b68ef82a47690c316f42fddb05baafaab56851',
             'benchmark_images':{'hr-collect-feedbacks':'sha256:feea1e450586282b55fcd96b44eb94b75fab506476d044e242cc2e7124e34a25',
                                 'hr-pick-interviewer-2':'sha256:7b350c0a59a42f52122f8aeac8ae7d5b1f2500b884f50370f5762f280fdf08f0'},
             'npc_model':'gpt-4.1-mini','caveats':['Single-run comparisons; configured plan and host setup differ.','Raw traces and operational snapshots remain local and may contain sensitive data.','Hashes identify local artifacts, not semantic correctness.'],
             'runs':rows}
    out=Path('benchmarks/manifests/autonomous_baseline.json');out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(payload,indent=2)+'\n')
    print('wrote',out,'runs',len(rows))
if __name__=='__main__':main()
