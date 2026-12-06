import json
import threading
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from tulga.agent.inference_safeguards import GuardedClient, InferenceLimitError
from tulga.agent.model_client import ModelResponse
from tulga.runtime.unified import reactive, semantic_extraction
from tulga.runtime.unified.neural_mapping import invoke_neural
from tulga.runtime.unified.semantic_extraction import interpret_information
from tests.test_flat_reactive import Echo
from tests.test_hybrid_agent import FakeClient
from tulga import TulgaAgent


def test_reactive_and_standalone_extraction_use_same_guarded_boundary():
    assert reactive.invoke_neural is invoke_neural
    assert semantic_extraction.invoke_neural is invoke_neural
    with TemporaryDirectory() as directory:
        client=FakeClient([{'kind':'respond','text':'ready'}, {'status':'resolved','value':{'attending':True}}])
        agent=TulgaAgent(client,Echo(),inference_record_dir=directory)
        guarded=agent._model
        task=agent.submit('respond',task_id='task');agent.advance()
        trace={}
        output=interpret_information(guarded,'Yes, I will attend','Record attendance','dict',source_references=['observation:1'],trace=trace)
        assert output['result']['value']=={'attending':True}
        assert output['provenance']=={'source_references':['observation:1'],'invocation_id':trace['invocation_id'],'source':'model interpretation'}
        assert client.prompts[1]['observation']=='Yes, I will attend'
        assert 'available_actions' not in client.prompts[1] and 'history' not in client.prompts[1]
        records=[json.loads(line) for line in Path(directory,'inferences.jsonl').read_text().splitlines()]
        ids=[r['id'] for r in records if r['status']=='completed']
        assert agent.evidence(task)['model_traces'][0]['invocation_id'] in ids
        assert trace['invocation_id'] in ids


def test_standalone_mappers_are_independently_replaceable():
    def custom_input(request,invocation_id):
        prompt,tools,context=semantic_extraction.map_input(request,invocation_id)
        prompt['instruction']+=' Use the stated output type.'
        return prompt,tools,context
    client=FakeClient([{'status':'resolved','value':7}])
    assert interpret_information(client,'seven','number','int',input_mapper=custom_input)['result']['value']==7
    assert client.prompts[0]['instruction'].endswith('Use the stated output type.')
    def custom_output(response,context):
        result=semantic_extraction.map_output(response,context)
        result['value']=8
        return result
    client=FakeClient([{'status':'resolved','value':7}])
    assert interpret_information(client,'seven','number','int',output_mapper=custom_output)['result']['value']==8
    assert client.prompts[0]['instruction']==semantic_extraction.INSTRUCTION


def test_invalid_semantic_output_records_mapping_or_validation_failure():
    trace={}
    with pytest.raises(ValueError):
        interpret_information(FakeClient([{'status':'invalid'}]),'x','extract','str',trace=trace)
    assert trace['failure']['stage']=='output_mapping'
    trace={}
    with pytest.raises((TypeError,ValueError)):
        interpret_information(FakeClient([{'status':'resolved','value':'not an integer'}]),'x','extract','int',trace=trace)
    assert trace['failure']['stage']=='semantic_validation'


def test_semantic_guard_rejects_before_model():
    with TemporaryDirectory() as directory:
        client=FakeClient([]);guarded=GuardedClient(client,limits={'semantic':100},record_dir=directory);trace={}
        with pytest.raises(InferenceLimitError):
            interpret_information(guarded,'x'*1000,'extract','str',trace=trace)
        assert client.prompts==[]
        assert trace['failure']['stage']=='model_invocation'
        assert json.loads(Path(directory,'inferences.jsonl').read_text())['status']=='rejected_before_submission'


def test_skill_interpretation_retains_source_and_model_provenance():
    from tulga.runtime.unified import TaskRuntime
    from tulga.runtime.unified.skills import SkillExecutor,SkillPlanner
    runtime=TaskRuntime();planner=SkillPlanner(FakeClient([{'status':'resolved','value':'summary'}]));runner=SkillExecutor(runtime,planner)
    plan={'steps':[{'id':'base','skill':'calculate','goal':'base','inputs':{'values':[1]},'output':'base'},
                   {'id':'extract','skill':'interpret_information','goal':'interpret','inputs':{'observations':[{'$output':'base'}],'requirement':'summarize','expected_type':'str'},'output':'result','depends_on':['base']}]}
    runner.install('task',plan,'root');runner.run_until_idle()
    binding=runtime.retrieve_binding('root','root:result')
    source=binding.provenance[-1]
    assert source['source']=='model interpretation'
    assert source['source_bindings']==['root:base']
    assert source['invocation_id']==planner.traces[-1]['invocation_id']


def test_concurrent_rebinding_cannot_change_inflight_referenced_value():
    entered=threading.Event();release=threading.Event();attempting=threading.Event();rebound=threading.Event();errors=[]
    class Slow(Echo):
        def execute(self,name,args,eid):
            entered.set()
            if not release.wait(5):raise RuntimeError('test timeout')
            return super().execute(name,args,eid)
    with TemporaryDirectory() as directory:
        backend=Slow();client=FakeClient([{'kind':'tool','name':'echo','arguments':{'value':{'$ref':{'binding':'task:source','path':[]}}}}])
        agent=TulgaAgent(client,backend,artifact_root=directory);task=agent.submit('use',task_id='task',inputs={'source':'old'},budget=2,conversational=True)
        runtime=agent._controller.runtime
        def advance():
            try:agent.advance(max_steps=1)
            except Exception as exc:errors.append(exc)
        def rebind():
            try:
                attempting.set();runtime.update_binding(task,'task:source','new',{'source':'test'},expected_version=1);rebound.set()
            except Exception as exc:errors.append(exc)
        a=threading.Thread(target=advance);a.start();assert entered.wait(5)
        b=threading.Thread(target=rebind);b.start();assert attempting.wait(5)
        try:assert not rebound.wait(0.15)
        finally:release.set()
        a.join(5);b.join(5)
        assert not a.is_alive() and not b.is_alive() and not errors
        assert backend.calls==[{'value':'old'}] and rebound.is_set()
        assert runtime.retrieve_binding(task,'task:source').value=='new'


def test_semantic_limit_applies_even_with_custom_prompt_shape():
    def custom_input(request,invocation_id):
        _,tools,context=semantic_extraction.map_input(request,invocation_id)
        return {'payload':'x'*1000},tools,context
    with TemporaryDirectory() as directory:
        client=FakeClient([]);guarded=GuardedClient(client,limits={'semantic':100,'other':5000},record_dir=directory)
        with pytest.raises(InferenceLimitError):
            interpret_information(guarded,'small','extract','str',input_mapper=custom_input)
        assert client.prompts==[]
        assert json.loads(Path(directory,'inferences.jsonl').read_text())['purpose']=='semantic'


def test_skill_planner_preserves_legacy_result_validation_boundary():
    from tulga.runtime.unified.skills import SkillPlanner
    planner=SkillPlanner(FakeClient([{'status':'resolved','value':'not an integer'}]))
    # The executor historically performs the declared-type check, not this
    # direct planner method; standalone extraction performs it itself.
    assert planner.interpret('source','extract','int')['value']=='not an integer'


def test_event_reply_preserves_observation_and_invocation_provenance():
    from tulga.runtime.unified import TaskRuntime
    from tulga.runtime.unified.events import Event
    from tulga.runtime.unified.skills import SkillExecutor, SkillPlanner
    from tulga.workflows.meeting_feedback import SimulatedMessenger, registry
    messenger=SimulatedMessenger();runtime=TaskRuntime(registry(messenger))
    planner=SkillPlanner(FakeClient([{'status':'resolved','value':'yes'}]));runner=SkillExecutor(runtime,planner)
    plan={'steps':[{'id':'ask','skill':'request_information','goal':'ask','inputs':{'recipient':'A','requirement':'answer','expected_type':'str','question':'Answer?'},'output':'reply'}]}
    runner.install('collect',plan,'task');runner.run_until_idle()
    key=next(iter(messenger.messages))
    runner.events.receive(Event('event-1','message_received','2026-12-01T00:00:00+00:00','fixture',{'text':'yes'},correlation_id=key))
    runner.run_until_idle()
    source=runtime.retrieve_binding('task','task:reply').provenance[-1]
    assert source['observation_id']=='event-1'
    assert source['source']=='model interpretation'
    assert source['invocation_id']==planner.traces[-1]['invocation_id']


def test_missing_provider_usage_remains_unknown():
    class Client:
        def complete(self,prompt):return ModelResponse('{"status":"resolved","value":"ok"}',raw={'usage':None})
    trace={}
    assert interpret_information(Client(),'source','extract','str',trace=trace)['result']['value']=='ok'
    assert trace['usage']['reasoning_tokens'] is None
