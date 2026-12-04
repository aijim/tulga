"""AppWorld official execution/evaluator compatibility check; no model calls."""
import json,os,sys
from pathlib import Path
from appworld import AppWorld
from adapters.appworld.backend import AppWorldBackend
from runtime.unified.redaction import redact

def main():
 output=Path(sys.argv[1]);
 if output.exists():raise ValueError('refusing to overwrite')
 output.parent.mkdir(parents=True,exist_ok=True);record={'kind':'scripted_compatibility_only','task':'50e1ac9_1','benchmark_commit':'42b5bcf3cd334fee33f0c37c02070a9f5807add5'}
 try:
  with AppWorld(task_id=record['task'],experiment_name='tulga-cross-deterministic-final',max_interactions=30) as world:
   backend=AppWorldBackend(world);record['capability_count']=len(backend.docs);before=world.task_completed()
   discovery=backend.execute('api_docs__show_app_descriptions',{'arguments_json':'{}'},'discovery');mutation=backend.execute('supervisor__complete_task',{'arguments_json':'{}'},'mutation');after=world.task_completed()
   evaluation=world.evaluate().to_dict();record.update(discovery_ok=not discovery['value']['output'].startswith('Execution failed'),mutation_ok=not mutation['value']['output'].startswith('Execution failed'),before=before,after=after,world_interactions=world.num_interactions,official_success=evaluation.get('success'),official_test_count=evaluation.get('num_tests'))
 except Exception as exc:record['error']=f'{type(exc).__name__}: {exc}'
 output.write_text(json.dumps(redact(record),indent=2));os.chmod(output,0o600);print(json.dumps(record))
if __name__=='__main__':main()
