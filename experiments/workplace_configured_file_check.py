"""Configured, model-free file workflow over the unified skill executor."""
import argparse,json,os
from adapters.workplace.docker_backend import DockerWorkspaceBackend
from runtime.unified import Action,ActionRegistry,TaskRuntime
from runtime.unified.skills import SkillExecutor,SkillPlanner

class NoModel:
 def complete(self,prompt):raise AssertionError('configured check must not call a model')

def main():
 p=argparse.ArgumentParser();p.add_argument('--container',required=True);p.add_argument('--catalog',required=True);p.add_argument('--output',required=True);a=p.parse_args()
 backend=DockerWorkspaceBackend(a.container);registry=ActionRegistry()
 for spec in backend.list_capabilities():
  if spec['name'] not in ('list_documents','download_document','read_pdf'):continue
  name=spec['name']
  def execute(_name=name,**args):return backend.execute(_name,args,'configured')
  registry.register(Action(name,execute,spec['inputs'],'dict',execution_type=spec.get('execution_type','unknown')))
 runtime=TaskRuntime(registry);runner=SkillExecutor(runtime,SkillPlanner(NoModel()),native_fn=lambda fid,n,args,key:runtime.execute_action(fid,n,args,idempotency_key=key))
 directory=a.catalog.rsplit('/',1)[0];plan={'steps':[
  {'id':'list','skill':'native_action','goal':'Inspect the authorized directory','inputs':{'name':'list_documents','arguments':{'remote_path':directory}},'output':'directory'},
  {'id':'download','skill':'native_action','goal':'Download the catalog','inputs':{'name':'download_document','arguments':{'remote_path':a.catalog,'path':'/workspace/tulga-configured.pdf'}},'output':'file','depends_on':['list']},
  {'id':'read','skill':'native_action','goal':'Extract the catalog text','inputs':{'name':'read_pdf','arguments':{'path':'/workspace/tulga-configured.pdf'}},'output':'text','depends_on':['download']}]}
 runner.install('Inspect the authorized catalog',plan,'configured');result=runner.run_until_idle()
 value=runtime.retrieve_binding('configured','configured:text').value
 report={'status':runtime.frames['configured'].status,'model_calls':len(runner.state['traces']),'errors':result['errors'],'text_characters':len(value['value']['text']),'steps':len(plan['steps'])}
 with open(a.output,'w') as f:json.dump(report,f,indent=2)
 os.chmod(a.output,0o600);print(json.dumps(report))
if __name__=='__main__':main()
