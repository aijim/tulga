"""Freeze pointers and hashes for local decision probes; never invoke a model."""
import hashlib,json,socket
from pathlib import Path
socket.socket.connect=lambda *a,**k:(_ for _ in ()).throw(RuntimeError('offline'))
socket.socket.connect_ex=socket.socket.connect

def main():
 cases=[
  ('clarification_and_incompatible_operations','results/accuracy_first_tau2_20261205/27_T1_inferences.json',[7,'request_snapshot','prompt'],['json_decision','native_tool']),
  ('entity_grounding','results/broad_retail/A1_93.json',['calls',6,'prompt'],['json_decision','native_tool']),
  ('deterministic_calculation','results/workplace_heldout_v1/ds-answer-spreadsheet-questions/skill/resume.json',['runtime_snapshot','agent_state','__skills__','traces',3,'prompt'],['original_semantic','deterministic_contract']),
  ('grouped_planning','results/workplace_modes_20261205/runs/hr-check-attendance-multiple-days-department-with-chat/P/inferences.json',[0,'request_snapshot','prompt'],['reactive_contract','procedural_contract']),
  ('planning_large_document','results/workplace_modes_20261205/runs/finance-create-10k-income-report/P/inferences.json',[3,'request_snapshot','prompt'],['full_view','projected_view']),
  ('reference_arguments','results/cross_benchmark/tau2_binding_10_reference_contract.json',['calls',0,'prompt'],['literal_optional','reference_optional']),
  ('bounded_inspection','results/cross_benchmark/tau2_inspection_10_bounded_inspect.json',['calls',0,'prompt'],['full_view','projected_view'])]
 frozen=[]
 for name,path,pointer,conditions in cases:
  file=Path(path);data=json.loads(file.read_text());obj=data
  for key in pointer:obj=obj[key]
  raw=json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(',',':'),default=str).encode()
  frozen.append({'id':name,'source':path,'pointer':pointer,'source_sha256':hashlib.sha256(file.read_bytes()).hexdigest(),'context_sha256':hashlib.sha256(raw).hexdigest(),'conditions':conditions,'decision_only':True})
 print(json.dumps({'kind':'prepared local fixed-context probes; no inference performed','cases':frozen,'controls':['same source evidence and policies within each pair','same available authorized capabilities','record exact transport and tool schemas','no external action execution','private raw prompts remain in ignored results'],'limitations':['historical contexts differ between cases','full versus projected conditions intentionally differ in direct visibility','native tools require a compatible local model and a separate tool-call transport','reactive and procedural schemas differ','evidence sufficiency and evaluator criteria require review before running']},indent=2))
if __name__=='__main__':main()
