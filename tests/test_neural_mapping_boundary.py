"""Model-free and recorded-response checks for the first neural boundary."""
import json
import subprocess
import sys
from dataclasses import FrozenInstanceError
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from tulga.agent.model_client import ModelResponse
from tulga.runtime.unified.reactive_mapping import map_input, map_output, verify_references
from tests.test_flat_reactive import Echo
from tests.test_hybrid_agent import FakeClient
from tulga import TulgaAgent


def test_runtime_executes_without_model_or_application_import():
    script = '''
import sys
from tulga.runtime.unified.core import Action, ActionRegistry, TaskRuntime
assert 'tulga.adapters.workplace.event_agent' not in sys.modules
assert 'tulga.agent.model_client' not in sys.modules
registry=ActionRegistry()
registry.register(Action('add', lambda x,y: x+y, {'x':'int','y':'int'}, 'int'))
r=TaskRuntime(registry);task=r.create_task('exact')
assert r.execute_action(task,'add',{'x':2,'y':3})==5
'''
    subprocess.run([sys.executable, '-c', script], check=True, timeout=15)


def test_input_mapper_can_be_swapped_independently():
    seen=[]
    def custom(request, invocation_id):
        prompt,tools,context=map_input(request,invocation_id)
        prompt['instruction']+=' Additional caller instruction.'
        seen.append(context)
        return prompt,tools,context
    client=FakeClient([{'kind':'respond','text':'done'}])
    agent=TulgaAgent(client,Echo(),reactive_input_mapper=custom)
    task=agent.submit('Say done',task_id='task')
    agent.advance()
    assert client.prompts[0]['instruction'].endswith('Additional caller instruction.')
    assert agent.outputs(task)[0]['value']=='done'
    assert agent.evidence(task)['model_traces'][0]['invocation_id']==seen[0].invocation_id
    assert agent.outputs(task)[0]['provenance'][0]['invocation_id']==seen[0].invocation_id
    records=[json.loads(line) for line in Path(agent._model.path).read_text().splitlines()]
    assert [record['id'] for record in records]==[seen[0].invocation_id,seen[0].invocation_id]
    with pytest.raises(FrozenInstanceError):seen[0].invocation_id='changed'


def test_output_mapper_can_be_swapped_independently():
    calls=[]
    def custom(response, context):
        calls.append(context.invocation_id)
        decision=map_output(response,context)
        decision['text']='mapped response'
        return decision
    client=FakeClient([{'kind':'respond','text':'raw response'}])
    agent=TulgaAgent(client,Echo(),reactive_output_mapper=custom)
    task=agent.submit('Respond',task_id='task')
    agent.advance()
    assert agent.outputs(task)[0]['value']=='mapped response'
    assert len(calls)==1
    assert 'Additional caller instruction.' not in client.prompts[0]['instruction']


def test_rebinding_after_input_mapping_never_executes_changed_value():
    class ChangingClient:
        agent=None
        def complete(self,prompt):
            runtime=self.agent._controller.runtime
            runtime.update_binding('task','task:source','replacement',{'source':'test'},expected_version=1)
            return ModelResponse(json.dumps({'kind':'tool','name':'echo','arguments':{'value':{'$ref':{'binding':'task:source','path':[]}}}}))
    with TemporaryDirectory() as directory:
        client=ChangingClient();backend=Echo()
        agent=TulgaAgent(client,backend,artifact_root=directory);client.agent=agent
        task=agent.submit('Use the original',task_id='task',inputs={'source':'original'},budget=1)
        agent.advance()
        assert agent.inspect(task)['status']=='blocked'
        assert backend.calls==[]
        assert agent.evidence(task)['receipts']==[]
        trace=agent.evidence(task)['model_traces'][0]
        assert 'changed since this inference' in trace['error']
        assert trace['mapping_references'][0]['version']==1


def test_unexposed_reference_is_rejected_before_action():
    with TemporaryDirectory() as directory:
        client=FakeClient([{'kind':'tool','name':'echo','arguments':{'value':{'$ref':{'binding':'secret','path':[]}}}}])
        backend=Echo();agent=TulgaAgent(client,backend,artifact_root=directory)
        task=agent.submit('Use available data',task_id='task',budget=1)
        runtime=agent._controller.runtime;runtime.create_task('other',task_id='other')
        runtime.create_binding('other',{'id':'secret','name':'secret','data_type':'str'})
        runtime.resolve_binding('other','secret','hidden',{'source':'test'})
        agent.advance()
        assert backend.calls==[]
        assert 'not exposed' in agent.evidence(task)['model_traces'][0]['error']


def test_nested_adapter_references_are_checked():
    captured=[]
    def input_mapper(request,invocation_id):
        result=map_input(request,invocation_id);captured.append(result[2]);return result
    with TemporaryDirectory() as directory:
        agent=TulgaAgent(FakeClient([{'kind':'respond','text':'ok'}]),Echo(),artifact_root=directory,reactive_input_mapper=input_mapper)
        task=agent.submit('read',task_id='task',inputs={'item':'old'},conversational=True)
        agent.advance()
        runtime=agent._controller.runtime
        runtime.update_binding(task,'task:item','new',{'source':'test'},expected_version=1)
        decision={'kind':'tool','name':'echo','arguments':{'arguments_json':json.dumps({'value':{'$ref':{'binding':'task:item','path':[]}}})}}
        with pytest.raises(ValueError,match='changed since this inference'):
            verify_references(decision,captured[0],runtime,task)


def test_default_json_prompt_shape_is_preserved():
    from tulga.runtime.unified.reactive import POLICY
    client=FakeClient([{'kind':'respond','text':'ok'}])
    agent=TulgaAgent(client,Echo())
    task=agent.submit('Test shape',task_id='shape',constraints=['keep'])
    agent.advance()
    actions=[{'name':a.name,'inputs':a.inputs,'description':a.description,'execution_type':a.execution_type}
             for a in agent._controller.runtime.registry.actions.values()]
    assert client.prompts[0]=={'instruction':POLICY,'goal':'Test shape','constraints':['keep'],
                               'available_actions':actions,'bindings':[],'history':[]}
    assert agent.inspect(task)['status']=='completed'


def test_default_native_prompt_and_tools_shape_is_preserved():
    from tulga.runtime.unified.reactive import NATIVE_POLICY, native_tools
    from tests.test_native_reactive_and_safeguards import NativeClient
    client=NativeClient([ModelResponse('done')])
    agent=TulgaAgent(client,Echo(),reactive_interface='native')
    task=agent.submit('Test native',task_id='native',constraints=['keep'])
    agent.advance()
    actions=[{'name':a.name,'inputs':a.inputs,'description':a.description,'execution_type':a.execution_type}
             for a in agent._controller.runtime.registry.actions.values()]
    assert client.requests[0]==({'instruction':NATIVE_POLICY,'goal':'Test native','constraints':['keep'],
                                 'available_actions':[a['name'] for a in actions],
                                 'bindings':[],'history':[]}, native_tools(actions))
    assert agent.inspect(task)['status']=='completed'


def test_custom_mappers_are_resupplied_on_restoration():
    calls=[]
    def output_mapper(response,context):
        calls.append(context.invocation_id)
        return map_output(response,context)
    with TemporaryDirectory() as directory:
        first=TulgaAgent(FakeClient([{'kind':'respond','text':'continue?'}]),Echo(),reactive_output_mapper=output_mapper)
        task=first.submit('conversation',task_id='task',conversational=True)
        first.advance()
        path=Path(directory)/'snapshot.json';first.save(path)
        restored=TulgaAgent.resume(path,FakeClient([{'kind':'respond','text':'done'}]),Echo(),reactive_output_mapper=output_mapper)
        restored.continue_task(task,'yes');restored.advance()
        assert len(calls)==2 and calls[0]!=calls[1]
        assert restored.inspect(task)['status']=='active'


def test_expression_reference_to_rebound_binding_is_rejected():
    class ChangingClient:
        agent=None
        def complete(self,prompt):
            runtime=self.agent._controller.runtime
            runtime.update_binding('task','task:source','replacement',{'source':'test'},expected_version=1)
            return ModelResponse(json.dumps({'kind':'tool','name':'echo','arguments':{'value':{'$expr':{'ref':{'binding':'task:source','path':[]}}}}}))
    with TemporaryDirectory() as directory:
        client=ChangingClient();backend=Echo()
        agent=TulgaAgent(client,backend,artifact_root=directory);client.agent=agent
        task=agent.submit('Use the original',task_id='task',inputs={'source':'original'},budget=1)
        agent.advance()
        assert backend.calls==[]
        assert 'changed since this inference' in agent.evidence(task)['model_traces'][0]['error']


def test_native_rebinding_is_rejected_before_execution():
    class ChangingClient:
        agent=None
        def complete_tools(self,prompt,tools):
            self.agent._controller.runtime.update_binding('task','task:source','new',{'source':'test'},expected_version=1)
            return ModelResponse('',tool_calls=[{'name':'echo','arguments':json.dumps({'value':{'$ref':{'binding':'task:source','path':[]}}})}])
    with TemporaryDirectory() as directory:
        client=ChangingClient();backend=Echo()
        agent=TulgaAgent(client,backend,artifact_root=directory,reactive_interface='native');client.agent=agent
        task=agent.submit('Use original',task_id='task',inputs={'source':'old'},budget=1)
        agent.advance()
        assert backend.calls==[]
        assert 'changed since this inference' in agent.evidence(task)['model_traces'][0]['error']
