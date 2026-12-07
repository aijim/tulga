import json,unittest
from adapters.appworld.backend import AppWorldBackend
from adapters.workplace.browser_backend import CombinedBackend
from agent.model_client import ModelResponse
from tulga import TulgaAgent

class Docs:
 def function_calling(self):return [{'function':{'name':'notes__add','description':'Create a note','parameters':{'type':'object','properties':{'text':{'type':'string'}},'required':['text'],'additionalProperties':False}}}]
class World:
 def __init__(self):self.task=type('Task',(),{'api_docs':Docs()})();self.calls=[]
 def execute(self,code):self.calls.append(code);return "{'id': 7}"
class Model:
 def __init__(self):self.items=[{'kind':'tool','name':'notes__add','arguments':{'arguments_json':json.dumps({'text':'hello'})}},{'kind':'respond','text':'done'}]
 def complete(self,prompt):return ModelResponse(json.dumps(self.items.pop(0)))
class AppWorldAdapterTests(unittest.TestCase):
 def test_appworld_execution_failure_is_not_reported_as_success(self):
  world=World();world.execute=lambda code:'Execution failed. Traceback:\nExample error'
  result=AppWorldBackend(world).execute('notes__add',{'arguments_json':'{"text":"x"}'},'id')
  self.assertEqual(result['status'],'failed');self.assertIn('Example error',result['error'])
  self.assertNotIn('effect_status',result)
 def test_execution_failure_reaches_reactive_history(self):
  world=World();world.execute=lambda code:'Execution failed. Traceback:\nExample error'
  model=Model();backend=AppWorldBackend(world);agent=TulgaAgent(model,CombinedBackend(backend))
  task=agent.submit('Add note',execution_mode='reactive',budget=2);agent.advance(max_steps=1)
  history=agent._controller.runtime.agent_state['__flat_reactive__'][task]['history']
  self.assertIn('Example error',history[-1]['error'])
 def test_reactive_completion_requires_actual_supervisor_call(self):
  world=World();world.done=False
  old_docs=world.task.api_docs.function_calling
  world.task.api_docs.function_calling=lambda:old_docs()+[{'function':{'name':'supervisor__complete_task','description':'Complete task','parameters':{'type':'object','properties':{},'additionalProperties':False}}}]
  world.task_completed=lambda:world.done
  def execute(code):
   world.calls.append(code)
   if 'supervisor.complete_task' in code:world.done=True
   return "{'message': 'ok'}"
  world.execute=execute
  model=Model();model.items=[{'kind':'respond','text':'done'}, {'kind':'tool','name':'supervisor__complete_task','arguments':{'arguments_json':'{}'}}, {'kind':'respond','text':'done'}]
  backend=AppWorldBackend(world);agent=TulgaAgent(model,CombinedBackend(backend),reactive_output_mapper=backend.map_reactive_output)
  task=agent.submit('Complete task',execution_mode='reactive',budget=3);agent.advance(max_steps=1)
  self.assertFalse(world.done);self.assertNotEqual(agent.inspect(task)['status'],'completed')
  history=agent._controller.runtime.agent_state['__flat_reactive__'][task]['history']
  self.assertIn('supervisor__complete_task',history[-1]['error'])
  agent.advance(max_steps=2);self.assertTrue(world.done);self.assertEqual(agent.inspect(task)['status'],'completed')
 def test_discovery_validation_and_fixed_code(self):
  world=World();b=AppWorldBackend(world);self.assertEqual(b.list_capabilities()[0]['name'],'notes__add')
  for args in ({'arguments_json':'{}'},{'arguments_json':'{"text":1}'},{'arguments_json':'{"text":"x","extra":2}'}):
   with self.assertRaises(Exception):b.validate('notes__add',args)
  with self.assertRaises(ValueError):b.validate('private__api',{'arguments_json':'{}'})
  b.execute('notes__add',{'arguments_json':json.dumps({'text':"'); import os #"})},'id');self.assertEqual(len(world.calls),1)
  import ast
  self.assertEqual(len(ast.parse(world.calls[0]).body),1)
 def test_public_runtime_captures_tool_result_and_budget(self):
  world=World();agent=TulgaAgent(Model(),CombinedBackend(AppWorldBackend(world)));task=agent.submit('Add note',execution_mode='reactive',budget=2);agent.advance()
  self.assertEqual(agent.inspect(task)['status'],'completed');self.assertEqual(agent.inspect(task)['model_calls'],2);self.assertEqual(len(world.calls),1)
  evidence=agent.evidence(task);self.assertTrue(evidence['receipts']);self.assertIn('id',json.dumps(agent.outputs(task,include_intermediate=True)))
 def test_native_object_arguments_are_serialized_and_still_validated(self):
  class NativeModel:
   def __init__(self,value):self.value=value
   def complete_tools(self,prompt,tools):
    return ModelResponse('',tool_calls=[{'name':'notes__add','arguments':json.dumps({'arguments_json':self.value})}])
  world=World();backend=AppWorldBackend(world)
  agent=TulgaAgent(NativeModel({'text':'hello'}),CombinedBackend(backend),reactive_interface='native',reactive_output_mapper=backend.map_reactive_output)
  agent.submit('Add note',execution_mode='reactive',budget=1);agent.advance();self.assertEqual(len(world.calls),1)
  invalid=World();backend=AppWorldBackend(invalid)
  agent=TulgaAgent(NativeModel({'text':123}),CombinedBackend(backend),reactive_interface='native',reactive_output_mapper=backend.map_reactive_output)
  agent.submit('Add note',execution_mode='reactive',budget=1);agent.advance();self.assertEqual(invalid.calls,[])
