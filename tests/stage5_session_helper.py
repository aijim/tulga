"""Isolated subprocess fixture for Stage 5; all services and models are fake."""
import json
import os
import socket
import sys
from pathlib import Path

from tulga import TulgaAgent
from tests.test_hybrid_agent import FakeClient
from tests.test_workplace_skill_collection import Backend, contacts


class FixtureBackend(Backend):
    def __init__(self, root, crash=False, fail_report=False):
        super().__init__()
        self.root = Path(root)
        self.crash = crash
        self.fail_report = fail_report

    def list_capabilities(self):
        return super().list_capabilities() + [
            {'name': 'write_file', 'description': 'Write an authorized fixture report',
             'inputs': {'path': 'str', 'content': 'str'}, 'execution_type': 'external_mutation'}]

    def validate(self, name, args):
        if name == 'write_file':
            if set(args) != {'path', 'content'} or args['path'] != '/report.txt' or not isinstance(args['content'], str):
                raise ValueError('unauthorized report')
            return dict(args)
        return super().validate(name, args)

    def execute(self, name, args, eid):
        self.validate(name, args)
        if name == 'request_reply':
            with (self.root / 'effects.jsonl').open('a', encoding='utf-8') as stream:
                stream.write(json.dumps({'execution_id': eid, 'recipient': args['sender']}) + '\n')
                stream.flush()
                os.fsync(stream.fileno())
            if self.crash:
                os._exit(31)
            return super().execute(name, args, eid)
        if self.fail_report:
            raise RuntimeError('fixture report service unavailable')
        (self.root / 'report.txt').write_text(args['content'], encoding='utf-8')
        self.actions.append({'name': name, 'id': eid})
        return {'status': 'completed', 'value': {'path': '/report.txt'}}


def workflow():
    return {'steps': [
        {'id': 'collect', 'skill': 'collect_information', 'goal': 'collect amounts',
         'inputs': {'recipients': ['A', 'B'], 'requirement': 'amount in minor units',
                    'expected_type': 'int', 'question': 'Amount?', 'deadline': '2099-01-01T00:00:00+00:00'}, 'output': 'replies'},
        {'id': 'sum', 'skill': 'calculate', 'goal': 'add exactly',
         'inputs': {'values': {'$output': 'replies'}, 'field': 'value', 'unit': 'minor_currency'},
         'output': 'total', 'depends_on': ['collect']},
        {'id': 'format', 'skill': 'interpret_information', 'goal': 'format result',
         'inputs': {'observations': [{'$output': 'total'}], 'requirement': 'Format the total as decimal text', 'expected_type': 'str'},
         'output': 'formatted', 'depends_on': ['sum']},
        {'id': 'write', 'skill': 'native_action', 'goal': 'write report',
         'inputs': {'name': 'write_file', 'arguments': {'path': '/report.txt', 'content': {'$output': 'formatted'}}},
         'output': 'report', 'depends_on': ['format']},
    ]}


def main():
    original_connect = socket.socket.connect
    socket.socket.connect = lambda self, address: (_ for _ in ()).throw(OSError('network disabled')) if self.family in (socket.AF_INET, socket.AF_INET6) else original_connect(self, address)
    phase, dirname = sys.argv[1:3]
    root = Path(dirname); snapshot = root / 'snapshot.json'
    if phase in ('start_before', 'start_wait', 'crash_after'):
        backend = FixtureBackend(root, crash=phase == 'crash_after')
        agent = TulgaAgent(FakeClient([]), backend, timeout_seconds=None)
        agent.execute('Collect, total and report', workflow(), contacts={k: v for k, v in contacts().items() if k in ('A', 'B')}, task_id='task', budget=3)
        agent.save(snapshot)
        if phase != 'start_before':
            agent.advance()
            agent.save(snapshot)
        print(json.dumps({'status': agent.inspect('task')['status'], 'pending': len(agent.inspect('task')['pending'])}))
        return
    responses = [{'status': 'resolved', 'value': 100}, {'status': 'resolved', 'value': 200}, {'status': 'resolved', 'value': '300'}]
    agent = TulgaAgent.resume(snapshot, FakeClient(responses), FixtureBackend(root, fail_report=phase == 'fail_report'))
    if phase == 'resume_before':
        agent.advance(); agent.save(snapshot)
        print(json.dumps({'pending': len(agent.inspect('task')['pending'])})); return
    if phase in ('receive', 'receive_no_save'):
        ids = [p['id'] for p in agent.inspect('task')['pending']]
        results = [{'status': 'completed', 'value': {'msg': 'second'}}, {'status': 'completed', 'value': {'msg': 'first'}}]
        applied = [agent.observe(eid, value) for eid, value in zip(reversed(ids), results)]
        duplicate = agent.observe(ids[-1], results[0])
        if phase == 'receive':agent.save(snapshot)
        print(json.dumps({'applied': applied, 'duplicate': duplicate, 'pending': len(agent.inspect('task')['pending'])})); return
    if phase in ('finish', 'fail_report'):
        agent.advance(); agent.save(snapshot)
        values = agent.outputs('task', include_intermediate=True)
        traces = agent._controller.skill_runner.state['traces']
        print(json.dumps({'status': agent.inspect('task')['status'],
                          'total': next((v['value'] for v in values if v['name'] == 'total'), None),
                          'model_invocations': sum(1 for t in traces if t.get('purpose') == 'interpretation' and t.get('invocation_id')),
                          'report_exists': (root / 'report.txt').exists(),
                          'errors': [e.get('error', '') for e in agent._controller.skill_runner.state['errors']]})); return
    raise ValueError('unknown phase')


if __name__ == '__main__':
    main()
