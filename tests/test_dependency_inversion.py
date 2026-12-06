"""Dependency and compatibility checks for the generic execution host."""
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.test_hybrid_agent import FakeClient
from tests.test_flat_reactive import Echo
from tulga import TulgaAgent


def test_model_free_runtime_and_public_nonworkplace_example_without_workplace_imports():
    script = '''
import sys
from tulga.runtime.unified.core import Action, ActionRegistry, TaskRuntime
r=ActionRegistry();r.register(Action('add',lambda x:x+1,{'x':'int'},'int'))
t=TaskRuntime(r);task=t.create_task('compute');assert t.execute_action(task,'add',{'x':2})==3
from tulga.examples.reactive_csv import main
main()
assert not any(name.startswith('tulga.adapters.workplace') for name in sys.modules)
assert 'tulga.workflows.meeting_feedback' not in sys.modules
assert 'tulga.agent.model_client' not in sys.modules
'''
    result=subprocess.run([sys.executable,'-c',script],capture_output=True,text=True,check=True,timeout=15)
    assert result.stdout.strip()=='Total: 3.30'


def test_generic_construction_has_no_workplace_session_state():
    agent=TulgaAgent(FakeClient([{'kind':'respond','text':'done'}]),Echo())
    task=agent.submit('answer',task_id='task');agent.advance()
    assert agent.inspect(task)['status']=='completed'
    assert type(agent._controller).__module__=='tulga.runtime.unified.execution_host'
    state=agent._controller.runtime.agent_state
    assert '__execution_host__' in state and '__workplace_events__' not in state
    assert 'skill_sessions' not in state['__execution_host__']
    assert 'skill_contacts' not in state['__execution_host__']
    assert 'generate_artifact' not in agent._controller.skill_runner.planner.skills


def test_old_generic_snapshot_state_is_migrated_on_restore():
    with TemporaryDirectory() as directory:
        agent=TulgaAgent(FakeClient([{'kind':'respond','text':'wait'}]),Echo())
        task=agent.submit('continue',task_id='task',conversational=True);agent.advance()
        path=Path(directory)/'old.snapshot.json';agent.save(path)
        snapshot=json.loads(path.read_text());state=snapshot['agent_state']
        state['__workplace_events__']=state.pop('__execution_host__')
        path.write_text(json.dumps(snapshot))
        restored=TulgaAgent.resume(path,FakeClient([{'kind':'respond','text':'done'}]),Echo())
        assert '__execution_host__' in restored._controller.runtime.agent_state
        assert '__workplace_events__' not in restored._controller.runtime.agent_state
        assert restored._controller._state()['event_source']=='workplace'
        restored.continue_task(task,'continue');restored.advance()
        assert restored._controller.runtime.agent_state['__flat_reactive__'][task]['last_response']=='done'


def test_legacy_workplace_backend_selects_application_controller():
    from tulga.adapters.workplace.event_agent import WorkplaceEventAgent
    from tests.test_workplace_skill_collection import Backend, contacts, plan
    agent=TulgaAgent(FakeClient([]),Backend(),timeout_seconds=None)
    assert isinstance(agent._controller,WorkplaceEventAgent)
    task=agent.execute('collect',plan(),contacts=contacts(),task_id='task',budget=4)
    agent.advance()
    assert len(agent.inspect(task)['pending'])==4


def test_generic_async_wait_and_restoration_without_application_adapter():
    class AsyncBackend:
        def list_capabilities(self):
            return [{'name':'request','description':'wait for a result','inputs':{'query':'str'},'asynchronous':True}]
        def validate(self,name,args):
            if name!='request' or set(args)!={'query'}:raise ValueError('invalid request')
            return dict(args)
        def execute(self,name,args,eid):return {'status':'waiting','continuation':{'query':args['query']}}
        def poll_pending(self,eid,pending):return {'status':'waiting'}
    with TemporaryDirectory() as directory:
        first=TulgaAgent(FakeClient([{'kind':'tool','name':'request','arguments':{'query':'x'}}]),AsyncBackend(),timeout_seconds=None)
        task=first.submit('wait',task_id='task');first.advance()
        eid=first.inspect(task)['pending'][0]['id']
        path=Path(directory)/'state';first.save(path)
        restored=TulgaAgent.resume(path,FakeClient([{'kind':'respond','text':'received'}]),AsyncBackend())
        assert restored.observe(eid,{'status':'completed','value':{'answer':'ok'}})
        assert not restored.observe(eid,{'status':'completed','value':{'answer':'ok'}})
        restored.advance()
        assert restored.inspect(task)['status']=='completed'
        assert restored.outputs(task)[0]['value']=='received'


def test_legacy_workplace_snapshot_with_pending_result_resumes_generically():
    from tulga.adapters.workplace.event_agent import WorkplaceEventAgent
    class AsyncBackend:
        def list_capabilities(self):
            return [{'name':'request','description':'wait','inputs':{'query':'str'},'asynchronous':True}]
        def validate(self,name,args):return dict(args)
        def execute(self,name,args,eid):return {'status':'waiting','continuation':{}}
        def poll_pending(self,eid,pending):return {'status':'waiting'}
    with TemporaryDirectory() as directory:
        first=TulgaAgent(FakeClient([{'kind':'tool','name':'request','arguments':{'query':'x'}}]),AsyncBackend(),timeout_seconds=None,controller_factory=WorkplaceEventAgent)
        task=first.submit('wait',task_id='task');first.advance()
        eid=first.inspect(task)['pending'][0]['id'];path=Path(directory)/'state';first.save(path)
        restored=TulgaAgent.resume(path,FakeClient([{'kind':'respond','text':'done'}]),AsyncBackend())
        assert restored._controller._state()['event_source']=='workplace'
        assert restored.observe(eid,{'status':'completed','value':{'answer':'ok'}})
        restored.advance()
        assert restored.inspect(task)['status']=='completed'
        assert restored.outputs(task)[0]['value']=='done'
