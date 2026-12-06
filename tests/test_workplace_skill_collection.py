import json
import tempfile
import unittest
from pathlib import Path

from tulga.adapters.workplace.event_agent import WorkplaceEventAgent
from tests.test_hybrid_agent import FakeClient


class Backend:
    @property
    def tulga_controller_factory(self):return WorkplaceEventAgent
    def __init__(self):self.actions=[]
    def list_capabilities(self):
        return [{'name':'request_reply','description':'send and wait','asynchronous':True,
                 'inputs':{'room_id':'str','sender':'str','headers':'str','text':'str'}}]
    def validate(self,name,args):
        if name!='request_reply' or set(args)!={'room_id','sender','headers','text'}:raise ValueError('invalid request')
        json.loads(args['headers']);return dict(args)
    def execute(self,name,args,eid):
        self.actions.append({'name':name,'args':args,'id':eid});return {'status':'waiting','continuation':{'id':eid}}
    def poll_pending(self,eid,pending):return {'status':'waiting'}
    def snapshot_state(self):return {'actions':self.actions}
    def restore_state(self,state):self.actions=state['actions']


def plan():
    return {'steps':[{'id':'collect','skill':'collect_information','goal':'collect values',
                      'inputs':{'recipients':['A','B','C','D'],'requirement':'amount in integer minor units',
                                'expected_type':'int','question':'Hello {recipient}, what amount?',
                                'deadline':'2099-01-01T00:00:00+00:00'},'output':'values'},
                     {'id':'sum','skill':'calculate','goal':'sum values',
                      'inputs':{'values':{'$output':'values'},'field':'value','unit':'minor_currency'},'output':'total','depends_on':['collect']}]}


def contacts():
    return {name:{'room_id':'room-'+name,'sender':'user-'+name,'headers':'{}'} for name in 'ABCD'}


class WorkplaceCollectionTests(unittest.TestCase):
    def test_expired_deadline_persists_and_does_not_send(self):
        from datetime import datetime,timedelta,timezone
        backend=Backend();agent=WorkplaceEventAgent(FakeClient([]),backend,timeout_seconds=None)
        agent.submit_skill_plan('Collect',plan(),contacts(),'collection',budget=4)
        deadline=(datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat()
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'state';out=agent.run_until_idle(deadline_at=deadline,snapshot_path=path)
            self.assertTrue(out['deadline_reached']);self.assertEqual(backend.actions,[])
            restored=WorkplaceEventAgent.restore(path,FakeClient([]),Backend());self.assertTrue(restored.run_until_idle()['deadline_reached']);self.assertEqual(restored._state()['execution_deadline'],deadline)
    def test_unauthorized_static_recipient_rejected_before_any_send(self):
        backend=Backend();agent=WorkplaceEventAgent(FakeClient([]),backend,timeout_seconds=None)
        limited=contacts();del limited['D']
        with self.assertRaises(PermissionError):agent.submit_skill_plan('Collect',plan(),limited,'collection',budget=4)
        self.assertEqual(backend.actions,[])

    def test_entity_specific_question_overrides_shared_request(self):
        backend=Backend();agent=WorkplaceEventAgent(FakeClient([]),backend,timeout_seconds=None)
        configured=contacts();configured['B']['question']='Special question for {recipient}'
        agent.submit_skill_plan('Collect',plan(),configured,'collection',budget=4);agent.run_until_idle()
        texts={item['args']['sender']:item['args']['text'] for item in backend.actions}
        self.assertEqual(texts['user-B'],'Special question for B')
        self.assertEqual(texts['user-A'],'Hello A, what amount?')

    def test_collected_replies_feed_semantic_interpretation_and_notification(self):
        class NotificationBackend(Backend):
            def list_capabilities(self):
                return super().list_capabilities()+[{'name':'service_request','inputs':{'url':'str','method':'str','headers':'str','body':'str'}}]
            def validate(self,name,args):
                if name=='service_request':return dict(args)
                return super().validate(name,args)
            def execute(self,name,args,eid):
                if name=='service_request':
                    self.actions.append({'name':name,'args':args,'id':eid})
                    return {'status':'completed','value':{'status_code':200,'body':json.dumps({'success':True,'message':{'_id':'sent'}})}}
                return super().execute(name,args,eid)
        client=FakeClient([{'status':'resolved','value':'good'}]*4+[{'status':'resolved','value':'summary'}])
        workflow=plan();workflow['steps']=workflow['steps'][:1]+[
            {'id':'summarize','skill':'interpret_information','goal':'interpret','inputs':{'observations':{'$output':'values'},'requirement':'summarize','expected_type':'str'},'output':'summary','depends_on':['collect']},
            {'id':'notify','skill':'notify','goal':'notify','inputs':{'recipient':'A','text':{'$output':'summary'}},'output':'sent','depends_on':['summarize']}]
        workflow['steps'][0]['inputs']['expected_type']='str'
        backend=NotificationBackend();agent=WorkplaceEventAgent(client,backend,timeout_seconds=None)
        agent.submit_skill_plan('Collect and communicate',workflow,contacts(),'collection',budget=5);agent.run_until_idle()
        pending=list(agent._state()['pending'])
        for eid in pending:agent.receive_result(eid,{'status':'completed','value':{'msg':'reply'}})
        agent.run_until_idle();self.assertEqual(agent.runtime.frames['collection'].status,'completed')
        self.assertEqual(json.loads(backend.actions[-1]['args']['body'])['text'],'summary')
        self.assertEqual(agent.skill_runner.state['budgets']['collection']['calls'],5)

    def test_fanout_restore_reverse_replies_and_integer_sum(self):
        client=FakeClient([{'status':'resolved','value':400},{'status':'resolved','value':300},
                           {'status':'resolved','value':200},{'status':'resolved','value':100}])
        backend=Backend();agent=WorkplaceEventAgent(client,backend,timeout_seconds=None)
        agent.submit_skill_plan('Collect and sum',plan(),contacts(),'collection',budget=4,constraints=['Use integer minor units'])
        result=agent.run_until_idle();self.assertEqual(result['waiting'],4)
        self.assertEqual([x['args']['text'] for x in backend.actions],['Hello '+n+', what amount?' for n in 'ABCD'])
        pending={v['arguments']['sender'][-1]:k for k,v in agent._state()['pending'].items()}
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'state';agent.save(path);backend=Backend();agent=WorkplaceEventAgent.restore(path,client,backend)
            for name in 'DCBA':
                agent.receive_result(pending[name],{'status':'completed','value':{'msg':'reply '+name}})
                agent.run_until_idle()
            self.assertEqual(agent.runtime.frames['collection'].status,'completed')
            self.assertEqual(agent.run_until_idle()['goal_satisfaction']['collection'],'unverified')
            self.assertEqual(agent.runtime.retrieve_binding('collection','collection:total').value,1000)
            self.assertIn('collection:values',agent.runtime.agent_state['__information__']['objects'][agent.runtime.retrieve_binding('collection','collection:total').data_ref]['provenance'][-1]['source_bindings'])
            self.assertEqual(len(agent.runtime.agent_state['__information__']['objects'][agent.runtime.retrieve_archived_binding('collection','collection:values').data_ref]['provenance'][-1]['source_bindings']),4)
            self.assertEqual(agent.skill_runner.state['budgets']['collection'],{'remaining':0,'calls':4})
            self.assertEqual(len(backend.actions),4)
            self.assertEqual(len(agent.skill_runner.state['traces']),4)
            self.assertTrue(all('Use integer minor units' in p['requirement'] for p in client.prompts))
            self.assertTrue(all('available_actions' not in p for p in client.prompts))

    def test_timeout_fails_without_semantic_interpretation(self):
        client=FakeClient([]);agent=WorkplaceEventAgent(client,Backend(),timeout_seconds=0)
        agent.submit_skill_plan('Collect and sum',plan(),contacts(),'collection',budget=4)
        agent.run_until_idle();agent.run_until_idle()
        self.assertNotEqual(agent.runtime.frames['collection'].status,'completed')
        self.assertTrue(agent.skill_runner.state['errors'])
        self.assertEqual(agent.skill_runner.state['budgets']['collection']['calls'],0)

    def test_exhausted_budget_cancels_collection_without_extra_model_call(self):
        agent=WorkplaceEventAgent(FakeClient([]),Backend(),timeout_seconds=None)
        agent.submit_skill_plan('Collect and sum',plan(),contacts(),'collection',budget=0);agent.run_until_idle()
        eid=next(iter(agent._state()['pending']));agent.receive_result(eid,{'status':'completed','value':{'msg':'10'}})
        agent.run_until_idle();agent.run_until_idle()
        self.assertNotEqual(agent.runtime.frames['collection'].status,'completed')
        self.assertEqual(agent.skill_runner.state['budgets']['collection']['calls'],0)
        self.assertTrue(any('budget exhausted' in item['error'] for item in agent.skill_runner.state['errors']))

    def test_partial_collection_preserved_when_other_reply_is_ambiguous(self):
        client=FakeClient([{'status':'resolved','value':100},
                           {'status':'clarify','question':'Can you clarify?'},
                           {'status':'clarify','question':'Still unclear?'}])
        agent=WorkplaceEventAgent(client,Backend(),timeout_seconds=None)
        workflow=plan();workflow['steps']=workflow['steps'][:1];workflow['steps'][0]['inputs']['recipients']=['A','B']
        agent.submit_skill_plan('Collect',workflow,contacts(),'collection',budget=3);agent.run_until_idle()
        pending={v['arguments']['sender'][-1]:k for k,v in agent._state()['pending'].items()}
        agent.receive_result(pending['A'],{'status':'completed','value':{'msg':'100'}});agent.run_until_idle()
        agent.receive_result(pending['B'],{'status':'completed','value':{'msg':'maybe'}});agent.run_until_idle()
        again=[k for k,v in agent._state()['pending'].items() if v['arguments']['sender']=='user-B' and v['status']=='waiting'][0]
        agent.receive_result(again,{'status':'completed','value':{'msg':'still uncertain'}});agent.run_until_idle()
        self.assertEqual(agent.runtime.frames['collection'].status,'blocked')
        self.assertEqual(agent.runtime.retrieve_binding('collection','collection:values:partial').value,[{'name':'A','value':100}])
        self.assertEqual(len(agent._state()['pending']),3)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'state';agent.save(path);restored=WorkplaceEventAgent.restore(path,client,Backend())
            self.assertEqual(restored.runtime.frames['collection'].status,'blocked')
            self.assertEqual(restored.runtime.retrieve_binding('collection','collection:values:partial').value,[{'name':'A','value':100}])
