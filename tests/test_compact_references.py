import ast
import json
from tempfile import TemporaryDirectory

import pytest

from adapters.appworld.backend import AppWorldBackend
from adapters.workplace.browser_backend import CombinedBackend
from agent.model_client import ModelResponse
from runtime.unified.compact_references import normalize_compact_arguments, parse_compact_reference
from tulga import TulgaAgent


def test_compact_grammar_and_escaping():
    exposed=['task:action_3', 'task:some.id']
    assert parse_compact_reference('$action_3.songs[0]["song.title"]',exposed,'task') == {
        '$ref': {'binding':'task:action_3','path':['songs',0,'song.title']}}
    assert parse_compact_reference('$["task:some.id"]["a.b"]',exposed,'task') == {
        '$ref': {'binding':'task:some.id','path':['a.b']}}
    assert parse_compact_reference('$$100',exposed,'task') == '$100'
    assert parse_compact_reference('price $action_3',exposed,'task') == 'price $action_3'
    for bad in ('$100','$action_3.', '$action_3[-1]', '$action_3[01]', '$action_3.x blah', '$action_3["x"'):
        with pytest.raises(ValueError):parse_compact_reference(bad,exposed,'task')
    with pytest.raises(PermissionError):parse_compact_reference('$secret',exposed,'task')
    with pytest.raises(ValueError,match='ambiguous'):
        parse_compact_reference('$x',['x','task:x'],'task')
    assert parse_compact_reference('$["x"]',['x','task:x'],'task')['$ref']['binding']=='x'


class World:
    def __init__(self):
        docs=[{'function':{'name':'sample__use','description':'use values','parameters':{
            'type':'object','properties':{'songs':{'type':'array'},'count':{'type':'integer'},'literal':{'type':'string'}},
            'required':['songs','count','literal'],'additionalProperties':False}}}]
        self.task=type('Task',(),{'api_docs':type('Docs',(),{'function_calling':lambda self:docs})()})()
        self.calls=[]
    def execute(self, code):
        self.calls.append(code)
        return '{"result": "ok"}'
    def task_completed(self):return True


class Client:
    def __init__(self, decision):self.decision=decision;self.prompts=[]
    def complete(self,prompt):self.prompts.append(json.loads(prompt));return ModelResponse(json.dumps(self.decision))


def make_agent(world,client,directory):
    backend=AppWorldBackend(world)
    return TulgaAgent(client,CombinedBackend(backend),artifact_root=directory,reactive_output_mapper=backend.map_reactive_output)


def test_appworld_nested_compact_references_preserve_types_and_external_literals():
    world=World()
    payload={'songs':'$source.songs','count':'$source.count','literal':'$$100'}
    client=Client({'kind':'tool','name':'sample__use','arguments':{'arguments_json':json.dumps(payload)}})
    with TemporaryDirectory() as directory:
        agent=make_agent(world,client,directory)
        agent.submit('use values',task_id='task',inputs={'source':{'songs':['$not_a_reference'],'count':2}},budget=1,compact_references=True)
        agent.advance()
        assert len(world.calls)==1
        code=ast.parse(world.calls[0]);call=code.body[0].value.args[0]
        args=ast.literal_eval(call.keywords[0].value)
        assert args=={'songs':['$not_a_reference'],'count':2,'literal':'$100'}
        assert 'whole-value references' in client.prompts[0]['instruction']
        state=agent._controller.runtime.agent_state['__flat_reactive__']['task']
        assert state['history'][0]['arguments']['arguments_json']['count']=={'$ref':{'binding':'task:source','path':['count']}}


def test_missing_stale_and_invalid_api_references_do_not_execute():
    for value in ('$missing.songs','$source.does_not_exist'):
        world=World();client=Client({'kind':'tool','name':'sample__use','arguments':{'arguments_json':json.dumps({'songs':value,'count':2,'literal':'ok'})}})
        with TemporaryDirectory() as directory:
            agent=make_agent(world,client,directory);agent.submit('use',task_id='task',inputs={'source':{'songs':[]}},budget=1,compact_references=True)
            agent.advance();assert world.calls==[]
    world=World()
    class Rebinding(Client):
        def complete(self,prompt):
            self.agent._controller.runtime.update_binding('task','task:source',{'songs':['new']},{'source':'test'},expected_version=1)
            return super().complete(prompt)
    client=Rebinding({'kind':'tool','name':'sample__use','arguments':{'arguments_json':json.dumps({'songs':'$source.songs','count':2,'literal':'ok'})}})
    with TemporaryDirectory() as directory:
        agent=make_agent(world,client,directory);client.agent=agent
        agent.submit('use',task_id='task',inputs={'source':{'songs':['old']}},budget=1,compact_references=True)
        agent.advance();assert world.calls==[]
        assert 'changed since this inference' in agent.evidence('task')['model_traces'][0]['error']


def test_resolved_value_must_pass_appworld_schema():
    world=World()
    payload={'songs':[],'count':'$source.count','literal':'ok'}
    client=Client({'kind':'tool','name':'sample__use','arguments':{'arguments_json':json.dumps(payload)}})
    with TemporaryDirectory() as directory:
        agent=make_agent(world,client,directory)
        agent.submit('use',task_id='task',inputs={'source':{'count':'not an integer'}},budget=1,compact_references=True)
        agent.advance()
        assert world.calls==[]
        assert 'ValidationError' in agent.evidence('task')['model_traces'][0]['error']


def test_other_tasks_binding_is_not_exposed():
    world=World()
    payload={'songs':'$other:secret','count':2,'literal':'ok'}
    client=Client({'kind':'tool','name':'sample__use','arguments':{'arguments_json':json.dumps(payload)}})
    with TemporaryDirectory() as directory:
        agent=make_agent(world,client,directory)
        agent.submit('use',task_id='task',budget=1,compact_references=True)
        runtime=agent._controller.runtime
        runtime.create_task('other',task_id='other')
        runtime.create_binding('other',{'id':'other:secret','name':'secret','data_type':'list'})
        runtime.resolve_binding('other','other:secret',['hidden'],{'source':'test'})
        agent.advance()
        assert world.calls==[]
        assert 'not exposed' in agent.evidence('task')['model_traces'][0]['error']


def test_structured_references_inside_json_remain_supported():
    world=World()
    payload={'songs':{'$ref':{'binding':'task:source','path':['songs']}},'count':2,'literal':'ok'}
    client=Client({'kind':'tool','name':'sample__use','arguments':{'arguments_json':json.dumps(payload)}})
    with TemporaryDirectory() as directory:
        agent=make_agent(world,client,directory)
        agent.submit('use',task_id='task',inputs={'source':{'songs':['x']}},budget=1,compact_references=True)
        agent.advance()
        assert len(world.calls)==1
        args=ast.literal_eval(ast.parse(world.calls[0]).body[0].value.args[0].keywords[0].value)
        assert args['songs']==['x']


def test_disabled_mode_keeps_dollar_prefixed_strings_literal():
    world=World();payload={'songs':[],'count':2,'literal':'$100'}
    client=Client({'kind':'tool','name':'sample__use','arguments':{'arguments_json':json.dumps(payload)}})
    with TemporaryDirectory() as directory:
        agent=make_agent(world,client,directory);agent.submit('use',task_id='task',budget=1)
        agent.advance()
        args=ast.literal_eval(ast.parse(world.calls[0]).body[0].value.args[0].keywords[0].value)
        assert args['literal']=='$100'


def test_json_tool_output_exposes_parsed_data():
    world=World();backend=AppWorldBackend(world)
    result=backend.execute('sample__use',{'arguments_json':json.dumps({'songs':[],'count':2,'literal':'ok'})},'id')
    assert result['value']['parsed_output']=={'result':'ok'}


def test_tool_json_output_can_be_referenced_by_the_next_action():
    class LoginWorld(World):
        def __init__(self):
            super().__init__()
            docs=[{'function':{'name':'auth__login','parameters':{'type':'object','properties':{},'additionalProperties':False}}},
                  {'function':{'name':'sample__use','parameters':{'type':'object','properties':{'token':{'type':'string'}},'required':['token'],'additionalProperties':False}}}]
            self.task.api_docs.function_calling=lambda:docs
        def execute(self,code):
            self.calls.append(code)
            return '{"access_token":"fixture-token"}' if 'auth.login' in code else '{"message":"ok"}'
    class Sequence:
        def __init__(self):self.items=iter([
            {'kind':'tool','name':'auth__login','arguments':{'arguments_json':'{}'}},
            {'kind':'tool','name':'sample__use','arguments':{'arguments_json':json.dumps({'token':'$action_1.value.parsed_output.access_token'})}},
        ])
        def complete(self,prompt):return ModelResponse(json.dumps(next(self.items)))
    world=LoginWorld()
    with TemporaryDirectory() as directory:
        agent=make_agent(world,Sequence(),directory)
        agent.submit('login and use',task_id='task',budget=2,compact_references=True)
        agent.advance()
        assert len(world.calls)==2
        assert ast.literal_eval(ast.parse(world.calls[1]).body[0].value.args[0].keywords[0].value)=={'token':'fixture-token'}


def test_opt_in_survives_snapshot_restore():
    from pathlib import Path
    world=World();decision={'kind':'tool','name':'sample__use','arguments':{'arguments_json':json.dumps({'songs':'$source.songs','count':'$source.count','literal':'ok'})}}
    with TemporaryDirectory() as directory:
        client=Client(decision);backend=AppWorldBackend(world)
        agent=TulgaAgent(client,CombinedBackend(backend),artifact_root=directory,reactive_output_mapper=backend.map_reactive_output)
        agent.submit('use',task_id='task',inputs={'source':{'songs':['a'],'count':1}},budget=1,compact_references=True)
        snapshot=Path(directory)/'snapshot.json';agent.save(snapshot)
        restored_world=World();restored_backend=AppWorldBackend(restored_world)
        restored=TulgaAgent.resume(snapshot,Client(decision),CombinedBackend(restored_backend),reactive_output_mapper=restored_backend.map_reactive_output)
        restored.advance()
        assert len(restored_world.calls)==1


def test_native_tool_accepts_compact_reference_in_typed_argument():
    class Backend:
        def __init__(self):self.calls=[]
        def list_capabilities(self):return []
    class Native:
        def complete_tools(self,prompt,tools):
            accept=next(t for t in tools if t['name']=='accept')
            assert {'type':'string','description':'A compact $binding reference or $$-escaped literal.'} in accept['parameters']['properties']['count']['anyOf']
            return ModelResponse('',tool_calls=[{'name':'accept','arguments':json.dumps({'count':'$source.count'})}])
    backend=Backend()
    with TemporaryDirectory() as directory:
        agent=TulgaAgent(Native(),backend,artifact_root=directory,reactive_interface='native')
        from runtime.unified.core import Action
        def accept(count):backend.calls.append({'count':count});return {'count':count}
        agent._controller.runtime.registry.register(Action('accept',accept,{'count':'int'},'dict'))
        agent.submit('use',task_id='task',inputs={'source':{'count':2}},budget=1,compact_references=True)
        agent.advance()
        assert backend.calls==[{'count':2}]
