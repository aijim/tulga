import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlsplit

from adapters.workplace.event_agent import WorkplaceEventAgent
from tests.test_hybrid_agent import FakeClient
from tests.test_workplace_skill_collection import Backend


class WorkplaceBackend(Backend):
    def list_capabilities(self):
        return super().list_capabilities()+[{'name':'service_request','description':'workplace service',
               'inputs':{'url':'str','method':'str','headers':'str','body':'str'}}]
    def validate(self,name,args):
        if name=='service_request':
            if set(args)!={'url','method','headers','body'}:raise ValueError('invalid service arguments')
            return dict(args)
        return super().validate(name,args)
    def execute(self,name,args,eid):
        if name!='service_request':return super().execute(name,args,eid)
        self.actions.append({'name':name,'args':args,'id':eid});path=urlsplit(args['url']).path
        if path.endswith('/users.list'):
            body={'success':True,'users':[{'name':n,'username':n.lower(),'_id':'id-'+n,'active':True} for n in ('A','B','C')]}
        elif path.endswith('/im.create'):
            body={'success':True,'room':{'rid':'room-'+json.loads(args['body'])['username']}}
        elif path.endswith('/chat.postMessage'):
            body={'success':True,'message':{'_id':'sent'}}
        else:raise ValueError('unexpected service')
        return {'status':'completed','value':{'status_code':200,'body':json.dumps(body)}}


def initial():
    return {'complete':False,'steps':[{'id':'find','skill':'native_action','goal':'find contacts',
       'inputs':{'name':'discover_contacts','arguments':{'names':['A','B','C']}},'output':'contacts'}]}


def fragment():
    return {'complete':True,'steps':[{'id':'collect','skill':'collect_information','goal':'collect responses',
       'inputs':{'recipients':['A','B'],'requirement':'feedback','expected_type':'str','question':'Feedback, {recipient}?'},
       'output':'feedback','depends_on':['find']},
       {'id':'review','skill':'interpret_information','goal':'summarize',
        'inputs':{'observations':{'$output':'feedback'},'requirement':'summarize','expected_type':'str'},
        'output':'review','depends_on':['collect']},
       {'id':'send','skill':'notify','goal':'notify',
        'inputs':{'recipient':'C','text':{'$output':'review'}},'output':'sent','depends_on':['review']}]}


class AutonomousWorkplaceTests(unittest.TestCase):
    def test_nested_output_reference_passes_exact_value_to_native_action(self):
        from runtime.unified import TaskRuntime,Action,ActionRegistry
        from runtime.unified.skills import SkillExecutor,SkillPlanner
        registry=ActionRegistry();registry.register(Action('double',lambda x:{'result':x*2},{'x':'int'},'dict'))
        runtime=TaskRuntime(registry);runner=SkillExecutor(runtime,SkillPlanner(FakeClient([])),native_fn=lambda frame,name,args,key:runtime.execute_action(frame,name,args,idempotency_key=key))
        workflow={'steps':[{'id':'sum','skill':'calculate','goal':'sum','inputs':{'values':[1,2]},'output':'sum'},
                           {'id':'double','skill':'native_action','goal':'double','inputs':{'name':'double','arguments':{'x':{'$output':'sum'}}},'output':'result','depends_on':['sum']}]}
        runner.install('Compute',workflow,'task');runner.run_until_idle()
        self.assertEqual(runtime.retrieve_binding('task','task:result').value,{'result':6})
        self.assertIn('task:sum',runtime.retrieve_binding('task','task:result').provenance[-1]['source_bindings'])

    def test_reactive_agent_uses_same_authenticated_contact_capabilities(self):
        task={'goal':'Ask A','tasks':[{'id':'find','goal':'find A'},
             {'id':'ask','goal':'ask A','depends_on':['find'],'outputs':[{'id':'answer','name':'answer','data_type':'str'}]}],
             'final_outputs':['answer']}
        client=FakeClient([task,{'kind':'execute_action','name':'discover_contacts','arguments':{'names':['A']}},
             {'kind':'complete_task'},{'kind':'execute_action','name':'request_information','arguments':{'recipient':'A','question':'Question?'},'intention_binding':'answer'},
             {'kind':'resolve_binding','binding_id':'answer','observation_id':'result:PLACEHOLDER','value':'yes'},
             {'kind':'complete_task'}])
        backend=WorkplaceBackend();agent=WorkplaceEventAgent(client,backend,timeout_seconds=None)
        agent.submit_reactive_task('Ask A','{}',task_id='reactive',budget=10);agent.run_until_idle()
        eid=next(iter(agent._state()['pending']));client.replies[0]['observation_id']='result:'+eid
        agent.receive_result(eid,{'status':'completed','value':{'msg':'yes'}});agent.run_until_idle()
        self.assertEqual(agent.runtime.frames['reactive'].status,'completed')
        self.assertEqual(agent.runtime.retrieve_binding('reactive','answer').value,'yes')

    def test_incremental_model_plan_discovery_restore_and_out_of_order_replies(self):
        client=FakeClient([initial(),fragment(),{'status':'resolved','value':'reply B'},
                           {'status':'resolved','value':'reply A'},{'status':'resolved','value':'combined'}])
        backend=WorkplaceBackend();agent=WorkplaceEventAgent(client,backend,timeout_seconds=None)
        agent.submit_autonomous_task('Ask A and B, then notify C','{}',task_id='auto',budget=5,allowed_people=['A','B','C'])
        outcome=agent.run_until_idle();self.assertEqual(outcome['waiting'],2)
        self.assertEqual(agent.skill_runner.state['selection']['auto'],'model_generated')
        ids={p['arguments']['sender'][-1]:eid for eid,p in agent._state()['pending'].items()}
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'snapshot';agent.save(path);backend=WorkplaceBackend();agent=WorkplaceEventAgent.restore(path,client,backend)
            for name in ('B','A'):
                agent.receive_result(ids[name],{'status':'completed','value':{'msg':'reply '+name}});agent.run_until_idle()
            self.assertEqual(agent.runtime.frames['auto'].status,'completed')
            self.assertEqual(agent.skill_runner.state['budgets']['auto'],{'remaining':0,'calls':5})
            self.assertEqual(sum(a['name']=='request_reply' for a in backend.actions),2)
            self.assertEqual(json.loads(backend.actions[-1]['args']['body'])['text'],'combined')
            self.assertEqual(client.prompts[1]['context']['prior_steps'][0]['id'],'find')
            self.assertEqual(client.prompts[2]['observation']['sender'],'B')
            self.assertIn('other recipients are handled independently',client.prompts[2]['requirement'])

    def test_invalid_plan_is_repaired_before_any_action(self):
        bad={'steps':[{'id':'bad','skill':'native_action','goal':'bad','inputs':{'name':'not_registered','arguments':{}},'output':'x'}]}
        client=FakeClient([bad,initial()]);backend=WorkplaceBackend();agent=WorkplaceEventAgent(client,backend)
        agent.submit_autonomous_task('Find contacts','{}',task_id='auto',budget=2)
        self.assertEqual(backend.actions,[]);self.assertEqual(len(agent.skill_runner.state['errors']),1)
        self.assertIn('native action',client.prompts[1]['validation_error'])
        self.assertEqual(agent.skill_runner.state['budgets']['auto']['remaining'],0)

    def test_rejects_unauthorized_contact_without_sending_messages(self):
        client=FakeClient([initial()]);backend=WorkplaceBackend();agent=WorkplaceEventAgent(client,backend)
        agent.submit_autonomous_task('Find contacts','{}',task_id='auto',budget=4,allowed_people=['A'])
        agent.run_until_idle()
        self.assertEqual(backend.actions,[])
        self.assertTrue(agent.skill_runner.state['errors'])

    def test_safe_failed_computation_can_be_replanned_once(self):
        bad={'steps':[{'id':'bad','skill':'calculate','goal':'sum','inputs':{'values':[1,'not-a-number']},'output':'bad_total'}]}
        fixed={'steps':[{'id':'fixed','skill':'calculate','goal':'sum','inputs':{'values':[1,2]},'output':'total'}]}
        client=FakeClient([bad,fixed]);agent=WorkplaceEventAgent(client,WorkplaceBackend())
        agent.submit_autonomous_task('Calculate','{}',task_id='auto',budget=2);agent.run_until_idle()
        self.assertEqual(agent.runtime.frames['auto'].status,'completed')
        self.assertEqual(agent.runtime.retrieve_binding('auto','auto:total').value,3)
        self.assertIn('numeric list required',client.prompts[1]['validation_error'])
        self.assertEqual(agent.skill_runner.state['budgets']['auto']['calls'],2)

    def test_failed_external_action_does_not_autonomously_repeat(self):
        workflow={'steps':[{'id':'find','skill':'native_action','goal':'find',
                   'inputs':{'name':'discover_contacts','arguments':{'names':['B']}},'output':'found'}]}
        client=FakeClient([workflow]);backend=WorkplaceBackend();agent=WorkplaceEventAgent(client,backend)
        agent.submit_autonomous_task('Find','{}',task_id='auto',budget=4,allowed_people=['A']);agent.run_until_idle()
        self.assertEqual(len(client.prompts),1);self.assertEqual(backend.actions,[])
        self.assertIn('auto',agent.skill_runner.state['blocked'])
