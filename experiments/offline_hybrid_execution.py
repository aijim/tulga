"""Existing controllers composed by an explicit trusted host; no model/network calls."""
import json,socket,tempfile
from pathlib import Path
socket.socket.connect=lambda *a,**k:(_ for _ in ()).throw(RuntimeError('offline'))
socket.socket.connect_ex=socket.socket.connect
from adapters.workplace.browser_backend import CombinedBackend
from adapters.workplace.table_processing import TableProcessingBackend
from tests.test_flat_reactive import Echo
from tests.test_hybrid_agent import FakeClient
from experiments.offline_workflow_evaluation import collection_case
from tulga import TulgaAgent

def main():
 table={'schema':{'employee':'string','days':'integer'},'rows':[{'employee':'A','days':2},{'employee':'A','days':3}]}
 spec={'operation':'group_aggregate','missing':'reject','group_by':['employee'],'aggregates':[{'column':'days','function':'sum','as':'days'}]}
 def action(binding):return {'kind':'tool','name':'process_table','arguments':{'binding':binding,'right_binding':'','spec_json':json.dumps(spec)}}
 with tempfile.TemporaryDirectory() as tmp:
  client=FakeClient([action('first:table'),{'kind':'respond','text':'first complete'},action('next:source'),{'kind':'respond','text':'finished'}])
  tools=CombinedBackend(TableProcessingBackend(),Echo());agent=TulgaAgent(client,tools,artifact_root=Path(tmp)/'artifacts',artifact_threshold=1)
  first=agent.submit('Group the fixture',task_id='first',inputs={'table':table});agent.advance();assert agent.inspect(first)['status']=='completed'
  original=next(b for b in agent.outputs(first,include_intermediate=True) if b['id']=='first:action_1');assert original['value']['rows']==[{'employee':'A','days':5}]
  procedure={'steps':[{'id':'group','skill':'native_action','goal':'group again','inputs':{'name':'process_table','arguments':{'binding':'procedure:source','right_binding':'','spec_json':json.dumps(spec)}},'output':'grouped'}]}
  work=agent.execute('Configured grouping',procedure,task_id='procedure',budget=0);agent.bind_information(work,'source',original['data_ref']);agent.advance();assert agent.inspect(work)['status']=='completed'
  result=agent.outputs(work)[0];assert result['value']['rows']==[{'employee':'A','days':5}]
  path=Path(tmp)/'snapshot';agent.save(path);agent=TulgaAgent.resume(path,client,CombinedBackend(TableProcessingBackend(),Echo()))
  next_task=agent.submit('Continue grouping',task_id='next');agent.bind_information(next_task,'source',result['data_ref']);agent.advance();assert agent.inspect(next_task)['status']=='completed'
  final=next(b for b in agent.outputs(next_task,include_intermediate=True) if b['id']=='next:action_1');assert final['value']==result['value']
  caps=set(agent._controller.runtime.registry.actions)
  from runtime.unified.skills import SKILLS
  direct=sorted(set(SKILLS)&caps)
  collection=collection_case(Path(tmp)/'collection',deterministic_prefix=True)
  out={'reactive_action':'completed','configured_procedure':'completed','reactive_continuation':'completed','procedure_reference_hydrated':True,'snapshot_restored':True,'fixture_decisions':4,'live_model_calls':0,'host_handoffs':2,'registered_actions_with_skill_names':direct,'collection':collection,'note':'Three tasks composed by host; reactive controller did not directly invoke a skill or select a strategy.'}
  print(json.dumps(out,indent=2))
if __name__=='__main__':main()
