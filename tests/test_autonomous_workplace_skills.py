import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlsplit

from tulga.adapters.workplace.event_agent import WorkplaceEventAgent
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
        from tulga.runtime.unified import TaskRuntime,Action,ActionRegistry
        from tulga.runtime.unified.skills import SkillExecutor,SkillPlanner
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
        self.assertEqual(len(client.prompts),3);self.assertEqual(backend.actions,[])
        self.assertIn('auto',agent.skill_runner.state['blocked'])
        self.assertEqual(agent.runtime.frames['auto'].status,'blocked')

    def test_unsupported_nested_type_rejected_before_action(self):
        bad={'steps':[{'id':'ask','skill':'request_information','goal':'ask',
             'inputs':{'recipient':'A','requirement':'feedback','expected_type':'list[imaginary]','question':'Question?'},'output':'answer'}]}
        client=FakeClient([bad,initial()]);backend=WorkplaceBackend();agent=WorkplaceEventAgent(client,backend)
        agent.submit_autonomous_task('Find contacts','{}',task_id='auto',budget=2)
        self.assertEqual(backend.actions,[]);self.assertIn('unsupported data type',client.prompts[1]['validation_error'])
        self.assertIn('list[TYPE]',client.prompts[0]['instruction'])

    def test_native_failure_replans_without_losing_completed_output(self):
        from tulga.runtime.unified import TaskRuntime,Action,ActionRegistry
        from tulga.runtime.unified.skills import SkillExecutor,SkillPlanner
        registry=ActionRegistry();calls=[]
        def fail():calls.append('fail');raise PermissionError('HTTP 401')
        registry.register(Action('lookup',fail,{},'dict',execution_type='mutable_read'))
        runtime=TaskRuntime(registry);client=FakeClient([]);prompts=[]
        def replan(root,error):
            prompts.append((error,runtime.retrieve_binding(root,root+':total').value))
            return {'steps':[{'id':'alternative','skill':'calculate','goal':'finish','inputs':{'values':[4,5]},'output':'answer'}]}
        runner=SkillExecutor(runtime,SkillPlanner(client),native_fn=lambda f,n,a,k:runtime.execute_action(f,n,a,idempotency_key=k),replan_fn=replan)
        plan={'steps':[{'id':'first','skill':'calculate','goal':'sum','inputs':{'values':[1,2]},'output':'total'},
                       {'id':'failed','skill':'native_action','goal':'lookup','inputs':{'name':'lookup','arguments':{}},'output':'data','depends_on':['first']}]}
        runner.install('test',plan,'root');runner.state.setdefault('selection',{})['root']='model_generated';runner.state.setdefault('budgets',{})['root']={'remaining':2,'calls':0}
        runner.run_until_idle();self.assertEqual(runtime.frames['root'].status,'completed');self.assertEqual(prompts[0][1],3)
        self.assertEqual(calls,['fail']);self.assertEqual(runner.state['outcomes']['root'][0]['error_type'],'authentication_error')

    def test_uncertain_external_side_effect_not_repeated_by_replan(self):
        from tulga.runtime.unified import TaskRuntime,Action,ActionRegistry
        from tulga.runtime.unified.skills import SkillExecutor,SkillPlanner
        registry=ActionRegistry();calls=[]
        def mutation():calls.append('send');raise RuntimeError('connection lost after send')
        registry.register(Action('mutate',mutation,{},'dict',execution_type='external_mutation'))
        runtime=TaskRuntime(registry);step=lambda ident:{'id':ident,'skill':'native_action','goal':'send','inputs':{'name':'mutate','arguments':{}},'output':ident}
        runner=SkillExecutor(runtime,SkillPlanner(FakeClient([])),native_fn=lambda f,n,a,k:runtime.execute_action(f,n,a,idempotency_key=k),replan_fn=lambda root,error:{'steps':[step('again')]})
        runner.install('test',{'steps':[step('first')]},'root');runner.state.setdefault('selection',{})['root']='model_generated';runner.state.setdefault('budgets',{})['root']={'remaining':2,'calls':0}
        runner.run_until_idle();self.assertEqual(calls,['send']);self.assertEqual(runtime.frames['root'].status,'blocked')
        self.assertTrue(runner.state['outcomes']['root'][0]['uncertain_side_effect'])

    def test_transient_read_retries_once_without_planner_call(self):
        from tulga.runtime.unified import TaskRuntime,Action,ActionRegistry
        from tulga.runtime.unified.skills import SkillExecutor,SkillPlanner
        calls=[]
        def read():
            calls.append(1)
            if len(calls)==1:raise TimeoutError('temporary network failure')
            return {'value':42}
        registry=ActionRegistry();registry.register(Action('read',read,{},'dict',execution_type='mutable_read'))
        runtime=TaskRuntime(registry);runner=SkillExecutor(runtime,SkillPlanner(FakeClient([])),native_fn=lambda f,n,a,k:runtime.execute_action(f,n,a,idempotency_key=k))
        runner.install('read',{'steps':[{'id':'read','skill':'native_action','goal':'read','inputs':{'name':'read','arguments':{}},'output':'result'}]},'root')
        runner.run_until_idle();self.assertEqual(calls,[1,1]);self.assertEqual(runtime.frames['root'].status,'completed')
        self.assertEqual(runtime.retrieve_binding('root','root:result').value,{'value':42})

    def test_replan_can_consume_resolved_partial_output(self):
        from tulga.runtime.unified import TaskRuntime
        from tulga.runtime.unified.skills import SkillExecutor,SkillPlanner
        runtime=TaskRuntime();runner=SkillExecutor(runtime,SkillPlanner(FakeClient([])))
        runner.install('sum',{'complete':False,'steps':[{'id':'first','skill':'calculate','goal':'first','inputs':{'values':[1]},'output':'first'}]},'root')
        runtime.create_binding('root',{'id':'root:partial','name':'partial','data_type':'list'})
        runtime.resolve_binding('root','root:partial',[{'value':2},{'value':3}],{'source':'partial collection'})
        runner.extend('root',{'steps':[{'id':'sum','skill':'calculate','goal':'sum partial','inputs':{'values':{'$output':'partial'},'field':'value'},'output':'total'}]})
        runner.run_until_idle();self.assertEqual(runtime.retrieve_binding('root','root:total').value,5)

    def test_incomplete_plan_without_planner_becomes_blocked(self):
        from tulga.runtime.unified import TaskRuntime
        from tulga.runtime.unified.skills import SkillExecutor,SkillPlanner
        runtime=TaskRuntime();runner=SkillExecutor(runtime,SkillPlanner(FakeClient([])))
        runner.install('sum',{'complete':False,'steps':[{'id':'first','skill':'calculate','goal':'first','inputs':{'values':[1]},'output':'first'}]},'root')
        runner.run_until_idle();self.assertEqual(runtime.frames['root'].status,'blocked')

    def test_replan_rejects_archived_output_before_creating_frame(self):
        from tulga.runtime.unified import TaskRuntime
        from tulga.runtime.unified.skills import SkillExecutor,SkillPlanner
        runtime=TaskRuntime();runner=SkillExecutor(runtime,SkillPlanner(FakeClient([])))
        runner.install('sum',{'complete':False,'steps':[{'id':'first','skill':'calculate','goal':'first','inputs':{'values':[1]},'output':'first'}]},'root')
        runtime.create_binding('root',{'id':'root:old','name':'old','data_type':'json'});runtime.store.archive_binding('root:old')
        with self.assertRaisesRegex(ValueError,'output binding already exists'):
            runner.extend('root',{'steps':[{'id':'new','skill':'calculate','goal':'sum','inputs':{'values':[1]},'output':'old'}]})
        self.assertNotIn('root:new',runtime.frames)

    def test_repeated_authorization_failure_blocks_without_planner_loop(self):
        from tulga.runtime.unified import TaskRuntime,Action,ActionRegistry
        from tulga.runtime.unified.skills import SkillExecutor,SkillPlanner
        calls=[]
        def read(path):calls.append(path);raise PermissionError('authorization_required_or_denied')
        registry=ActionRegistry();registry.register(Action('document',read,{'path':'str'},'dict',execution_type='mutable_read'))
        runtime=TaskRuntime(registry);plans=[]
        def replan(root,error):
            plans.append(error);return {'steps':[{'id':'second','skill':'native_action','goal':'try alternative','inputs':{'name':'document','arguments':{'path':'different'}},'output':'different'}]}
        runner=SkillExecutor(runtime,SkillPlanner(FakeClient([])),native_fn=lambda f,n,a,k:runtime.execute_action(f,n,a,idempotency_key=k),replan_fn=replan)
        runner.install('read',{'steps':[{'id':'first','skill':'native_action','goal':'read','inputs':{'name':'document','arguments':{'path':'initial'}},'output':'first'}]},'root')
        runner.state.setdefault('selection',{})['root']='model_generated';runner.state.setdefault('budgets',{})['root']={'remaining':5,'calls':0}
        runner.run_until_idle();self.assertEqual(calls,['initial','different']);self.assertEqual(len(plans),1);self.assertEqual(runtime.frames['root'].status,'blocked')

    def test_skill_completion_without_contract_does_not_claim_goal_verified(self):
        from tulga.runtime.unified import TaskRuntime
        from tulga.runtime.unified.skills import SkillExecutor,SkillPlanner
        runtime=TaskRuntime();runner=SkillExecutor(runtime,SkillPlanner(FakeClient([])))
        runner.install('sum',{'steps':[{'id':'sum','skill':'calculate','goal':'sum','inputs':{'values':[1]},'output':'total'}]},'root')
        result=runner.run_until_idle();self.assertEqual(runtime.frames['root'].status,'completed')
        self.assertEqual(result['completion_assessments']['root']['structural'],'unverified');self.assertEqual(result['completion_assessments']['root']['semantic'],'unverified')

    def test_missing_completion_requirement_blocks_and_persists(self):
        from tulga.runtime.unified import TaskRuntime
        from tulga.runtime.unified.skills import SkillExecutor,SkillPlanner
        runtime=TaskRuntime();runner=SkillExecutor(runtime,SkillPlanner(FakeClient([])))
        runner.install('sum',{'steps':[{'id':'sum','skill':'calculate','goal':'sum','inputs':{'values':[1]},'output':'total'}]},'root',completion_contract={'checks':[{'kind':'resolved','binding':'root:required'}]})
        runner.run_until_idle();self.assertEqual(runtime.frames['root'].status,'blocked');self.assertEqual(runner.state['completion_assessments']['root']['structural'],'unsatisfied')
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'state';runtime.save(path);restored=TaskRuntime.load(path)
            self.assertEqual(restored.agent_state['__skills__']['completion_contracts']['root']['checks'][0]['binding'],'root:required')
            self.assertEqual(restored.frames['root'].status,'blocked')

    def test_deterministic_completion_contract_does_not_claim_semantic_satisfaction(self):
        from tulga.runtime.unified import TaskRuntime
        from tulga.runtime.unified.skills import SkillExecutor,SkillPlanner
        runtime=TaskRuntime();runner=SkillExecutor(runtime,SkillPlanner(FakeClient([])))
        runner.install('sum',{'steps':[{'id':'sum','skill':'calculate','goal':'sum','inputs':{'values':[1,2]},'output':'total'}]},'root',completion_contract={'checks':[{'kind':'equals','binding':'root:total','value':3}]})
        result=runner.run_until_idle();self.assertEqual(result['completion_assessments']['root']['structural'],'satisfied');self.assertEqual(result['completion_assessments']['root']['semantic'],'unverified')

    def test_unmet_completion_requirement_can_replan_without_losing_output(self):
        from tulga.runtime.unified import TaskRuntime
        from tulga.runtime.unified.skills import SkillExecutor,SkillPlanner
        runtime=TaskRuntime();calls=[]
        def replan(root,error):
            calls.append(error);return {'steps':[{'id':'required','skill':'calculate','goal':'produce required','inputs':{'values':[2]},'output':'required'}]}
        runner=SkillExecutor(runtime,SkillPlanner(FakeClient([])),replan_fn=replan)
        runner.install('sum',{'steps':[{'id':'sum','skill':'calculate','goal':'sum','inputs':{'values':[1]},'output':'total'}]},'root',completion_contract={'checks':[{'kind':'equals','binding':'root:required','value':2}]})
        runner.state.setdefault('selection',{})['root']='model_generated';runner.state.setdefault('budgets',{})['root']={'remaining':1,'calls':0}
        runner.run_until_idle();self.assertEqual(runtime.frames['root'].status,'completed');self.assertEqual(len(calls),1)
        self.assertEqual(runner.state['completion_assessments']['root']['structural'],'satisfied')

    def test_completion_receipt_must_be_terminal_and_in_task_scope(self):
        from tulga.runtime.unified import TaskRuntime
        from tulga.runtime.unified.completion_contract import validate_contract
        runtime=TaskRuntime();runtime.create_task('goal',task_id='root');runtime.create_subtask('root','child',task_id='child');runtime.create_task('other',task_id='other')
        runtime.receipts['done']={'signature':{'frame':'child','action':'deliver'},'result':{'status':'completed'}}
        runtime.receipts['waiting']={'signature':{'frame':'child','action':'deliver'},'result':{'status':'waiting'}}
        runtime.receipts['other']={'signature':{'frame':'other','action':'deliver'},'result':{'status':'completed'}}
        def check(key):return {'checks':[{'kind':'action_completed','receipt_key':key,'action':'deliver'}]}
        validate_contract(runtime,'root',check('done'))
        for key in ('waiting','other','missing'):
            with self.assertRaises(ValueError):validate_contract(runtime,'root',check(key))

    def test_completion_contract_reports_partial_without_implying_semantic_success(self):
        from tulga.runtime.unified import TaskRuntime
        from tulga.runtime.unified.skills import SkillExecutor,SkillPlanner
        runtime=TaskRuntime();runner=SkillExecutor(runtime,SkillPlanner(FakeClient([])))
        runner.install('sum',{'steps':[{'id':'sum','skill':'calculate','goal':'sum','inputs':{'values':[1]},'output':'total'}]},'root',completion_contract={'checks':[{'kind':'resolved','binding':'root:total'},{'kind':'resolved','binding':'root:missing'}]})
        result=runner.run_until_idle();assessment=result['completion_assessments']['root']
        self.assertEqual(assessment['structural'],'partial');self.assertEqual(assessment['semantic'],'unverified');self.assertEqual(runtime.frames['root'].status,'blocked')

    def test_unknown_completion_check_is_unverifiable(self):
        from tulga.runtime.unified import TaskRuntime
        from tulga.runtime.unified.skills import SkillExecutor,SkillPlanner
        runtime=TaskRuntime();runner=SkillExecutor(runtime,SkillPlanner(FakeClient([])))
        runner.install('sum',{'steps':[{'id':'sum','skill':'calculate','goal':'sum','inputs':{'values':[1]},'output':'total'}]},'root',completion_contract={'checks':[{'kind':'semantic_magic','binding':'root:total'}]})
        result=runner.run_until_idle();self.assertEqual(result['completion_assessments']['root']['structural'],'unverifiable');self.assertEqual(runtime.frames['root'].status,'blocked')

    def test_completed_fragment_does_not_consume_active_plan_limit(self):
        from tulga.runtime.unified import TaskRuntime
        from tulga.runtime.unified.skills import SkillExecutor,SkillPlanner
        runtime=TaskRuntime();runner=SkillExecutor(runtime,SkillPlanner(FakeClient([])),replan_fn=lambda root,error:None)
        first={'complete':False,'steps':[{'id':'old'+str(i),'skill':'calculate','goal':'sum','inputs':{'values':[i]},'output':'old'+str(i)} for i in range(10)]}
        runner.install('test',first,'root')
        # Execute the first fragment without requesting an extension.
        runner.replan_fn=None
        for i,step in enumerate(first['steps']):
            fid='root:'+step['id'];bid='root:'+step['output'];runtime.create_subtask('root','sum',outputs=[bid],task_id=fid);runtime.create_binding(fid,{'id':bid,'name':step['output'],'data_type':'number','visibility':'descendants'});runtime.resolve_binding(fid,bid,i,{'test':True});runtime.complete_task(fid)
        fragment={'steps':[{'id':'new'+str(i),'skill':'calculate','goal':'sum','inputs':{'values':[i]},'output':'new'+str(i)} for i in range(24)]}
        runner.extend('root',fragment);self.assertEqual(len(runner.state['plans']['root']['steps']),24);self.assertEqual(len(runner.state['archived_steps']['root']),10)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'state';runtime.save(path);runtime=TaskRuntime.load(path);runner=SkillExecutor(runtime,SkillPlanner(FakeClient([])));runner.run_until_idle()
            self.assertEqual(runtime.frames['root'].status,'completed');self.assertEqual(len(runner.state['archived_steps']['root']),10)

    def test_archived_dependency_stays_enforced(self):
        from tulga.runtime.unified import TaskRuntime
        from tulga.runtime.unified.skills import SkillExecutor,SkillPlanner
        runtime=TaskRuntime();runner=SkillExecutor(runtime,SkillPlanner(FakeClient([])))
        first={'complete':False,'steps':[{'id':'old','skill':'calculate','goal':'sum','inputs':{'values':[2]},'output':'old'}]}
        runner.install('test',first,'root');runtime.create_subtask('root','sum',outputs=['root:old'],task_id='root:old');runtime.create_binding('root:old',{'id':'root:old','name':'old','data_type':'number','visibility':'descendants'});runtime.resolve_binding('root:old','root:old',2,{'test':True});runtime.complete_task('root:old')
        step={'id':'new','skill':'calculate','goal':'sum','inputs':{'values':[{'$output':'old'}]},'output':'new'}
        with self.assertRaisesRegex(ValueError,'producer must be a dependency'):runner.extend('root',{'steps':[step]})
        self.assertEqual(len(runner.state['plans']['root']['steps']),1)
        step['depends_on']=['old'];runner.extend('root',{'steps':[step]});runner.run_until_idle();self.assertEqual(runtime.retrieve_binding('root','root:new').value,2)

    def test_deadline_stops_before_next_action_and_snapshot_resumes(self):
        import time
        from datetime import datetime,timedelta,timezone
        from tulga.runtime.unified import TaskRuntime,Action,ActionRegistry
        from tulga.runtime.unified.skills import SkillExecutor,SkillPlanner
        calls=[]
        def action(value):
            calls.append(value)
            if value==1:time.sleep(.08)
            return {'value':value}
        registry=ActionRegistry();registry.register(Action('op',action,{'value':'int'},'dict',execution_type='mutable_read'))
        runtime=TaskRuntime(registry)
        def executor(r):return SkillExecutor(r,SkillPlanner(FakeClient([])),native_fn=lambda f,n,a,k:r.execute_action(f,n,a,idempotency_key=k))
        runner=executor(runtime);plan={'steps':[{'id':'a','skill':'native_action','goal':'first','inputs':{'name':'op','arguments':{'value':1}},'output':'a'},{'id':'b','skill':'native_action','goal':'second','inputs':{'name':'op','arguments':{'value':2}},'output':'b','depends_on':['a']}]}
        runner.install('test',plan,'root');deadline=(datetime.now(timezone.utc)+timedelta(seconds=.03)).isoformat()
        result=runner.run_until_idle(deadline_at=deadline);self.assertTrue(result['deadline_reached']);self.assertEqual(calls,[1]);self.assertEqual(runtime.frames['root'].status,'active')
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'state';runtime.save(path);restored=TaskRuntime.load(path,registry=registry);runner=executor(restored)
            runner.run_until_idle(deadline_at=(datetime.now(timezone.utc)+timedelta(seconds=10)).isoformat())
            self.assertEqual(calls,[1,2]);self.assertEqual(restored.frames['root'].status,'completed')

    def test_extension_keeps_waiting_frame_active(self):
        from tulga.runtime.unified import TaskRuntime
        from tulga.runtime.unified.skills import SkillExecutor,SkillPlanner
        runtime=TaskRuntime();runner=SkillExecutor(runtime,SkillPlanner(FakeClient([])),send_fn=lambda f,r,q,k:{'message_id':'message-1'})
        plan={'complete':False,'steps':[{'id':'done','skill':'calculate','goal':'sum','inputs':{'values':[1]},'output':'done'},{'id':'ask','skill':'request_information','goal':'ask','inputs':{'recipient':'A','requirement':'answer','expected_type':'str','question':'Question?'},'output':'answer'}]}
        runner.install('test',plan,'root');runner.run_until_idle();self.assertEqual(runtime.frames['root:ask'].status,'waiting')
        runner.extend('root',{'steps':[{'id':'next','skill':'calculate','goal':'next','inputs':{'values':[2]},'output':'next'}]})
        self.assertEqual([x['id'] for x in runner.state['plans']['root']['steps']],['ask','next']);self.assertEqual([x['id'] for x in runner.state['archived_steps']['root']],['done']);self.assertEqual(runtime.frames['root:ask'].status,'waiting')
