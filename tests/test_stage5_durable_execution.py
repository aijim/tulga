"""Offline integration and fault-injection checks for event-driven execution."""
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest


def run_phase(phase, root, expected=0):
    result = subprocess.run([sys.executable, '-m', 'tests.stage5_session_helper', phase, str(root)],
                            capture_output=True, text=True, timeout=20)
    assert result.returncode == expected, (result.returncode, result.stderr)
    return json.loads(result.stdout) if result.stdout.strip() else None


def effects(root):
    path = Path(root) / 'effects.jsonl'
    return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []


def test_full_workflow_across_three_process_boundaries():
    with TemporaryDirectory() as root:
        start=run_phase('start_wait',root)
        assert start['pending']==2 and len(effects(root))==2
        received=run_phase('receive',root)
        assert received['applied']==[True,True] and received['duplicate'] is False
        result=run_phase('finish',root)
        assert result['status']=='completed' and result['total']==300
        assert result['model_invocations']==3 and result['report_exists']
        assert (Path(root)/'report.txt').read_text()=='300'
        assert len(effects(root))==2


def test_restore_before_send_executes_requests_once():
    with TemporaryDirectory() as root:
        result=run_phase('start_before',root)
        assert result['pending']==0 and effects(root)==[]
        assert run_phase('resume_before',root)['pending']==2
        assert len(effects(root))==2


def test_crash_after_external_effect_before_receipt_is_unresolved():
    with TemporaryDirectory() as root:
        run_phase('crash_after',root,expected=31)
        assert len(effects(root))==1
        data=json.loads((Path(root)/'snapshot.json').read_text())
        state=data['agent_state']['__workplace_events__']
        assert state['pending']=={} and not data['receipts']
        assert data['frames']['task']['status']=='active'
        # The stale snapshot cannot distinguish a pre-send crash. Do not replay
        # this uncertain operation; the external fixture shows why reconciliation is needed.


def test_downstream_report_failure_does_not_repeat_completed_requests():
    with TemporaryDirectory() as root:
        run_phase('start_wait',root);run_phase('receive',root)
        result=run_phase('fail_report',root)
        assert result['status']=='blocked' and not result['report_exists']
        assert result['total']==300 and len(effects(root))==2
        assert any('fixture report service unavailable' in e for e in result['errors'])


def test_corrupt_snapshot_is_rejected_without_external_effects():
    from tests.stage5_session_helper import FixtureBackend
    from tests.test_hybrid_agent import FakeClient
    from tulga import TulgaAgent
    with TemporaryDirectory() as root:
        path=Path(root)/'bad.json';path.write_text('{invalid')
        with pytest.raises(ValueError):TulgaAgent.resume(path,FakeClient([]),FixtureBackend(root))
        assert effects(root)==[]


def test_unpersisted_received_results_require_redelivery():
    with TemporaryDirectory() as root:
        run_phase('start_wait',root)
        assert run_phase('receive_no_save',root)['applied']==[True,True]
        # Another process restores the older snapshot and receives the events
        # again; the previous in-memory deliveries were never durable.
        assert run_phase('receive',root)['applied']==[True,True]
        assert run_phase('finish',root)['status']=='completed'
        assert len(effects(root))==2


def test_inconsistent_pending_state_is_accepted_but_cannot_progress():
    from tests.stage5_session_helper import FixtureBackend
    from tests.test_hybrid_agent import FakeClient
    from tulga import TulgaAgent
    with TemporaryDirectory() as root:
        run_phase('start_wait',root)
        path=Path(root)/'snapshot.json';snapshot=json.loads(path.read_text())
        snapshot['agent_state']['__workplace_events__']['pending'].clear()
        path.write_text(json.dumps(snapshot))
        agent=TulgaAgent.resume(path,FakeClient([]),FixtureBackend(root))
        assert agent.inspect('task')['pending']==[]
        assert any(f['status']=='waiting' for f in agent._controller.runtime.snapshot()['frames'].values())
        agent.advance(max_steps=10)
        assert agent.inspect('task')['status']!='completed'
        assert len(effects(root))==2


def test_invalid_interpretation_preserves_received_observation():
    from tests.stage5_session_helper import FixtureBackend, workflow
    from tests.test_hybrid_agent import FakeClient
    from tests.test_workplace_skill_collection import contacts
    from tulga import TulgaAgent
    with TemporaryDirectory() as root:
        agent=TulgaAgent(FakeClient([{'status':'resolved','value':'not-an-integer'}]),FixtureBackend(root),timeout_seconds=None)
        task=agent.execute('collect',workflow(),contacts={k:v for k,v in contacts().items() if k in ('A','B')},task_id='task',budget=3)
        agent.advance();eid=agent.inspect(task)['pending'][0]['id']
        assert agent.observe(eid,{'status':'completed','value':{'msg':'unclear'}})
        agent.advance()
        assert agent._controller.runtime.retrieve_observation('result:'+eid)['event']['payload']['result']['value']['msg']=='unclear'
        assert agent.inspect(task)['status']=='blocked'
        assert len(effects(root))==2


def test_cancellation_records_late_result_without_replaying_send():
    from tests.stage5_session_helper import FixtureBackend, workflow
    from tests.test_hybrid_agent import FakeClient
    from tests.test_workplace_skill_collection import contacts
    from tulga import TulgaAgent
    with TemporaryDirectory() as root:
        agent=TulgaAgent(FakeClient([]),FixtureBackend(root),timeout_seconds=None)
        task=agent.execute('collect',workflow(),contacts={k:v for k,v in contacts().items() if k in ('A','B')},task_id='task',budget=3)
        agent.advance();eid=agent.inspect(task)['pending'][0]['id'];agent.cancel(task)
        assert not agent.observe(eid,{'status':'completed','value':{'msg':'late'}})
        assert agent._controller.runtime.retrieve_observation('late:'+eid)['result']['value']['msg']=='late'
        assert agent.inspect(task)['status']=='cancelled' and len(effects(root))==2


def test_independent_tasks_wait_and_restore_without_cross_delivery():
    from tests.stage5_session_helper import FixtureBackend
    from tests.test_hybrid_agent import FakeClient
    from tests.test_workplace_skill_collection import contacts
    from tulga import TulgaAgent
    with TemporaryDirectory() as root:
        def plan(person):
            return {'steps':[{'id':'collect','skill':'collect_information','goal':'collect',
                              'inputs':{'recipients':[person],'requirement':'amount', 'expected_type':'int',
                                        'question':'Amount?', 'deadline':'2099-01-01T00:00:00+00:00'},'output':'replies'}]}
        agent=TulgaAgent(FakeClient([]),FixtureBackend(root),timeout_seconds=None)
        for person in ('A','B'):
            agent.execute('collect '+person,plan(person),contacts={person:contacts()[person]},task_id='task_'+person,budget=3)
        agent.advance()
        ids={person:agent.inspect('task_'+person)['pending'][0]['id'] for person in ('A','B')}
        path=Path(root)/'snapshot.json';agent.save(path)
        agent=TulgaAgent.resume(path,FakeClient([{'status':'resolved','value':100},{'status':'resolved','value':200}]),FixtureBackend(root))
        assert agent.observe(ids['B'],{'status':'completed','value':{'msg':'reply B'}})
        assert agent.observe(ids['A'],{'status':'completed','value':{'msg':'reply A'}})
        agent.advance()
        for person in ('A','B'):
            observation=agent._controller.runtime.retrieve_observation('result:'+ids[person])
            assert observation['event']['payload']['result']['value']['msg']=='reply '+person
            assert observation['event']['task_id'].startswith('task_'+person+':')
        assert all(agent.inspect('task_'+person)['status']=='completed' for person in ('A','B'))
        assert len(effects(root))==2
