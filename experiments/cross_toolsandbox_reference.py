"""ToolSandbox matched-model reference-policy runner via official scenario loop."""
import json,os,sys
from pathlib import Path
import experiments.cross_toolsandbox_pilot as pilot
from experiments.cross_toolsandbox_responses import ResponsesOfficialAgent
from adapters.toolsandbox.reference_role import ReferenceSandboxRole
mode=os.environ.get('TULGA_SANDBOX_REFERENCE_MODE','')
if mode not in ('full_history','compact_optional','reference_contract','official'):raise ValueError('invalid reference policy')
pilot.OfficialAgent=ResponsesOfficialAgent
pilot.TulgaSandboxRole=lambda client,budget:ReferenceSandboxRole(client,budget,mode=mode)
if __name__=='__main__':
 pilot.main()
 path=Path(sys.argv[sys.argv.index('--output')+1])/'run.json';data=json.loads(path.read_text());data['reference_policy']=mode;data['reasoning_effort']='medium';data['baseline_transport']='Responses bridge' if mode=='official' else None;data['warning']='Same model; role prompts, execution interfaces, budget and simulator trajectories differ.';path.write_text(json.dumps(data,ensure_ascii=False,indent=2,default=str));os.chmod(path,0o600)
