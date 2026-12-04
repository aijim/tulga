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
