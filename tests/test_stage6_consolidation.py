"""Focused offline checks for restored state and common neural invocation."""
import json
from pathlib import Path

import pytest

from tulga.agent.inference_safeguards import GuardedClient, InferenceLimitError
from tulga.runtime.unified.execution_host import SnapshotConsistencyError
from tulga.runtime.unified.planner import LLMPlanner
from tulga.runtime.unified.skills import SkillPlanner
from tests.stage5_session_helper import FixtureBackend
from tests.test_flat_reactive import Echo
from tests.test_hybrid_agent import FakeClient
from tests.test_stage5_durable_execution import run_phase
from tulga import TulgaAgent


def test_planners_share_guard_and_preserve_existing_contracts(tmp_path):
    client=FakeClient([{'steps':[{'id':'a','skill':'calculate','goal':'sum','inputs':{'values':[1,2]},'output':'total'}]},
                       {'kind':'complete_task'}, {'status':'resolved','topic':'other'}])
    guarded=GuardedClient(client,record_dir=tmp_path)
    skill=SkillPlanner(guarded);assert skill.plan('sum').steps[0].skill=='calculate'
    planner=LLMPlanner(guarded);assert planner.select_action({}).kind=='complete_task'
    assert planner.interpret_observation({'text':'ok'},{}).status=='resolved'
    records=[json.loads(line) for line in (tmp_path/'inferences.jsonl').read_text().splitlines()]
    complete={r['id']:r for r in records if r['status']=='completed'}
    assert [complete[t['invocation_id']]['purpose'] for t in (skill.traces[0],*planner.traces)]==['planning','planning','semantic']
    assert 'skills' in client.prompts[0] and client.prompts[1]['purpose']=='action_selection'
    assert client.prompts[2]['observation']=={'text':'ok'}


def test_planning_limit_rejects_before_provider(tmp_path):
    client=FakeClient([]);guarded=GuardedClient(client,limits={'planning':100},record_dir=tmp_path)
    planner=SkillPlanner(guarded)
    with pytest.raises(InferenceLimitError):planner.plan('sum')
    assert not client.prompts
    assert planner.traces[0]['failure']['stage']=='model_invocation'


def test_optional_completion_assessment_uses_common_journal(tmp_path):
    client=FakeClient([{'kind':'respond','text':'ok'},{'status':'satisfied','reason':'done'}])
    agent=TulgaAgent(client,Echo(),inference_record_dir=tmp_path)
    task=agent.submit('answer',task_id='task',budget=2,semantic_verification=True);agent.advance()
    assert agent.inspect(task)['status']=='completed'
    traces=agent._controller.runtime.agent_state['__flat_reactive__'][task]['traces']
    verification=next(x for x in traces if x['purpose']=='semantic_completion')
    records=[json.loads(line) for line in (tmp_path/'inferences.jsonl').read_text().splitlines()]
    assert any(r['status']=='completed' and r['id']==verification['invocation_id'] and r['purpose']=='semantic' for r in records)


def test_missing_pending_frame_rejected_before_backend_restoration(tmp_path):
    run_phase('start_wait',tmp_path)
    path=tmp_path/'snapshot.json';snapshot=json.loads(path.read_text())
    pending=next(iter(snapshot['agent_state']['__workplace_events__']['pending'].values()))
    pending['frame']='missing-frame';path.write_text(json.dumps(snapshot))
    backend=FixtureBackend(tmp_path)
    with pytest.raises(SnapshotConsistencyError) as error:TulgaAgent.resume(path,FakeClient([]),backend)
    assert any('missing frame' in item for item in error.value.diagnostics)
    assert backend.actions==[]


def test_missing_recorded_event_is_rejected(tmp_path):
    run_phase('start_wait',tmp_path);run_phase('receive',tmp_path)
    path=tmp_path/'snapshot.json';snapshot=json.loads(path.read_text())
    host=snapshot['agent_state']['__workplace_events__'];entry=next(iter(host['pending'].values()))
    del snapshot['agent_state']['__event_manager__']['inbox'][entry['event_id']]
    path.write_text(json.dumps(snapshot))
    with pytest.raises(SnapshotConsistencyError,match='missing recorded event'):
        TulgaAgent.resume(path,FakeClient([]),FixtureBackend(tmp_path))
