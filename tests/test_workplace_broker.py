import json
import unittest
import tempfile
from pathlib import Path
from tulga.runtime.unified import TaskRuntime
from tulga.adapters.workplace.broker import WorkplaceBroker

class Backend:
    def __init__(self): self.calls=[]
    def list_capabilities(self): return [{'name':'read_file'}]
    def validate(self,name,args):
        if set(args) != {'path'} or not isinstance(args['path'],str): raise ValueError('invalid args')
        return dict(args)
    def execute(self,name,args,eid): self.calls.append(eid);return {'status':'waiting'}
    def poll(self,eid): return {'status':'completed','value':{'path':'/workspace/test','content':'exact'}}

class WorkplaceBrokerTests(unittest.TestCase):
    def test_delegate_restore_and_duplicate(self):
        r=TaskRuntime();r.create_task('root',task_id='root');b=Backend();broker=WorkplaceBroker(r,b)
        out=broker.submit('root','read_file',{'path':'/workspace/test'});eid=out['request']['id']
        self.assertEqual(r.frames['root'].status,'waiting')
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'state.json';r.save(path);restored=TaskRuntime.load(path)
        broker=WorkplaceBroker(restored,b)
        broker.poll(eid);self.assertEqual(restored.frames['root'].status,'active')
        pending=restored.agent_state['__skills__']['pending'][eid]
        self.assertEqual(restored.retrieve_binding('root',pending['binding']).value,{'path':'/workspace/test','content':'exact'})
        self.assertFalse(broker.deliver(eid,{'status':'completed','value':{'path':'/workspace/test','content':'exact'}}))
        with self.assertRaises(ValueError):broker.deliver(eid,{'status':'completed','value':'different'})
        self.assertEqual(len(b.calls),1)
    def test_invalid_and_failed_action(self):
        r=TaskRuntime();r.create_task('root',task_id='root');b=Backend();broker=WorkplaceBroker(r,b)
        with self.assertRaises(ValueError):broker.submit('root','read_file',{'wrong':1})
        self.assertEqual(r.frames['root'].status,'active')
        eid=broker.submit('root','read_file',{'path':'/workspace/test'})['request']['id']
        broker.deliver(eid,{'status':'failed','error':'unavailable'})
        self.assertEqual(r.frames['root'].status,'active')
        p=r.agent_state['__skills__']['pending'][eid]
        self.assertEqual(r.store.get_binding(p['binding']).validity,'invalid')

class DockerBackendTests(unittest.TestCase):
    def test_paths_and_tool_arguments_are_validated(self):
        from tulga.adapters.workplace.docker_backend import DockerWorkspaceBackend
        b=DockerWorkspaceBackend('official-task-container')
        self.assertEqual(len(b.list_capabilities()),14)
        with self.assertRaises(ValueError): b.validate('read_file',{'path':'/utils/eval.py'})
        with self.assertRaises(ValueError): b.validate('write_file',{'path':'/workspace/a','content':12})
        with self.assertRaises(ValueError): b.validate('other',{'path':'/workspace/a'})
        with self.assertRaises(ValueError): b.validate('service_request',{'url':'http://example.com:3000/','method':'GET','headers':'{}','body':''})
        self.assertEqual(b.validate('service_request',{'url':'http://the-agent-company.com:8092/remote.php/webdav/','method':'PROPFIND','headers':'{}','body':''})['method'],'PROPFIND')
        self.assertEqual(b.validate('download_file',{'url':'http://the-agent-company.com:8092/status.php','headers':'{}','path':'/workspace/status.json'})['path'],'/workspace/status.json')
        with self.assertRaises(ValueError):b.validate('download_file',{'url':'http://example.com:8092/status.php','headers':'{}','path':'/workspace/status.json'})

class PlannerBridgeTests(unittest.TestCase):
    def test_existing_planner_executes_a_registered_capability(self):
        from tulga.adapters.workplace.agent import WorkplaceAgent
        from tests.test_hybrid_agent import FakeClient
        class Instant(Backend):
            def list_capabilities(self):return [{'name':'read_file','description':'Read a file','inputs':{'path':'str'}}]
            def execute(self,name,args,eid):return {'status':'completed','value':{'content':'exact'}}
        client=FakeClient([{'kind':'tool','name':'read_file','arguments':{'path':'/workspace/test'}},{'kind':'respond','text':'Done'}])
        agent=WorkplaceAgent(client,Instant(),'Inspect a file',completion_contract={'required_actions':[{'action':'read_file','arguments':{'path':'/workspace/test'}}]})
        self.assertEqual(agent.advance()['status'],'running')
        outcome=agent.advance();self.assertEqual(outcome['text'],'Done');self.assertEqual(outcome['status'],'completed')
        self.assertEqual(agent.state.runtime.frames['tau'].goal,'Inspect a file');self.assertEqual(agent.state.runtime.frames['tau'].status,'completed')
        pending=list(agent.state.runtime.agent_state['__skills__']['pending'].values())
        self.assertEqual(agent.state.runtime.retrieve_binding('tau',pending[0]['binding']).value,{'content':'exact'})

class BrowserBoundaryTests(unittest.TestCase):
    def test_only_benchmark_services_allowed(self):
        from tulga.adapters.workplace.browser_backend import approved
        self.assertTrue(approved('http://the-agent-company.com:3000/home'))
        self.assertFalse(approved('https://the-agent-company.com:3000/home'))
        self.assertFalse(approved('http://example.com:3000/home'))
        self.assertFalse(approved('http://the-agent-company.com:2999/api/reset-rocketchat'))

class WorkplaceLifecycleTests(unittest.TestCase):
    def test_missing_contract_blocks_without_mutation(self):
        from tulga.adapters.workplace.agent import WorkplaceAgent
        from tests.test_hybrid_agent import FakeClient
        class Instant(Backend):
            def list_capabilities(self):return [{'name':'read_file','description':'Read a file','inputs':{'path':'str'}}]
        agent=WorkplaceAgent(FakeClient([{'kind':'respond','text':'Done'}]),Instant(),'Inspect')
        self.assertEqual(agent.advance()['status'],'blocked')
        self.assertEqual(agent.state.runtime.frames['tau'].status,'active')
    def test_restore_waiting_and_complete(self):
        from tulga.adapters.workplace.agent import WorkplaceAgent
        from tests.test_hybrid_agent import FakeClient
        class Delayed(Backend):
            def list_capabilities(self):return [{'name':'read_file','description':'Read a file','inputs':{'path':'str'}}]
        backend=Delayed();contract={'required_actions':[{'action':'read_file','arguments':{'path':'/workspace/test'}}]}
        a=WorkplaceAgent(FakeClient([{'kind':'tool','name':'read_file','arguments':{'path':'/workspace/test'}}]),backend,'Inspect',completion_contract=contract)
        step=a.advance();self.assertEqual(step['status'],'waiting')
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'snapshot.json';a.save(path)
            a=WorkplaceAgent.restore(path,FakeClient([{'kind':'respond','text':'Done'}]),backend)
            a.receive_event({'type':'action_result','execution_id':step['execution_id'],'result':{'status':'completed','value':{'content':'exact'}}})
            self.assertEqual(a.run_until_idle()['status'],'completed');self.assertEqual(a.state.runtime.frames['tau'].status,'completed')
            self.assertFalse(a.receive_result(step['execution_id'],{'status':'completed','value':{'content':'exact'}}));self.assertIsNone(a.next_message)
            self.assertEqual(len(backend.calls),1)
    def test_failed_action_cannot_satisfy_contract(self):
        from tulga.adapters.workplace.agent import WorkplaceAgent
        from tests.test_hybrid_agent import FakeClient
        class Failing(Backend):
            def list_capabilities(self):return [{'name':'read_file','description':'Read a file','inputs':{'path':'str'}}]
            def execute(self,name,args,eid):return {'status':'failed','error':'broken'}
        a=WorkplaceAgent(FakeClient([{'kind':'tool','name':'read_file','arguments':{'path':'/workspace/test'}},{'kind':'respond','text':'Done'}]),Failing(),'Inspect',completion_contract={'required_actions':[{'action':'read_file','arguments':{'path':'/workspace/test'}}]})
        a.advance();self.assertEqual(a.advance()['status'],'blocked');self.assertEqual(a.state.runtime.frames['tau'].status,'active')

class WorkplaceBudgetTests(unittest.TestCase):
    def test_step_budget_is_persisted(self):
        from tulga.adapters.workplace.agent import WorkplaceAgent
        from tests.test_hybrid_agent import FakeClient
        class Instant(Backend):
            def list_capabilities(self):return [{'name':'read_file','description':'Read a file','inputs':{'path':'str'}}]
            def execute(self,name,args,eid):return {'status':'completed','value':{'content':'exact'}}
        b=Instant();a=WorkplaceAgent(FakeClient([{'kind':'tool','name':'read_file','arguments':{'path':'/workspace/test'}}]),b,'Inspect',completion_contract={'required_actions':[]});a.step_budget=1
        self.assertEqual(a.run_until_idle()['reason'],'execution budget exhausted')
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'state.json';a.save(path);a=WorkplaceAgent.restore(path,FakeClient([]),b)
            self.assertEqual(a.run_until_idle()['reason'],'execution budget exhausted')

class DecisionNormalizationTests(unittest.TestCase):
    def test_only_unambiguous_registered_action_is_normalized_and_recorded(self):
        from tulga.adapters.workplace.decision_client import DecisionClient
        from tests.test_hybrid_agent import FakeClient
        client=DecisionClient(FakeClient([{'kind':'read_file','arguments':{'path':'/workspace/a'}},{'kind':'read_file','name':'other','arguments':{}},{'kind':'unknown','arguments':{}}]),['read_file'])
        import json
        self.assertEqual(json.loads(client.complete('{}').text),{'kind':'tool','name':'read_file','arguments':{'path':'/workspace/a'}})
        self.assertEqual(json.loads(client.normalizations[0]['original'])['kind'],'read_file')
        self.assertEqual(json.loads(client.complete('{}').text)['name'],'other')
        self.assertEqual(json.loads(client.complete('{}').text)['kind'],'unknown')
        self.assertEqual(len(client.normalizations),1)

class ReplyRoutingTests(unittest.TestCase):
    def test_correlated_sender_time_and_room(self):
        import json
        from tulga.adapters.workplace.replies import RocketChatReplies
        class Service:
            def execute(self,name,args,eid):
                self.last_url=args['url']
                return {'status':'completed','value':{'status_code':200,'body':json.dumps({'success':True,'messages':[{'_id':'old','ts':'2026-12-04T00:00:00Z','u':{'username':'alice'}},{'_id':'other','ts':'2026-12-04T01:01:00Z','u':{'username':'bob'}},{'_id':'reply','ts':'2026-12-04T01:02:00Z','u':{'username':'alice'}}]})}}
        service=Service();b=RocketChatReplies(service);args={'room_id':'room-one','sender':'alice','after_timestamp':'2026-12-04T01:00:00Z','headers':'{}'}
        self.assertEqual(b.execute('wait_for_message',args,'e')['status'],'waiting')
        result=b.poll_pending('e',{'action':'wait_for_message','arguments':args})
        self.assertEqual(result['value']['_id'],'reply');self.assertIn('roomId=room-one',service.last_url)

    def test_reply_sender_can_be_user_id_or_username(self):
        import json
        from tulga.adapters.workplace.replies import RocketChatReplies
        class Service:
            def execute(self,name,args,eid):
                return {'status':'completed','value':{'status_code':200,'body':json.dumps({'success':True,'messages':[
                    {'_id':'wrong','ts':'2026-12-04T01:01:00Z','u':{'_id':'other-id','username':'bob'}},
                    {'_id':'old','ts':'2026-12-04T00:01:00Z','u':{'_id':'alice-id','username':'alice'}},
                    {'_id':'right','ts':'2026-12-04T01:02:00Z','u':{'_id':'alice-id','username':'alice'}}]})}}
        backend=RocketChatReplies(Service())
        for sender in ('alice-id','alice'):
            args={'room_id':'room-one','sender':sender,'after_timestamp':'2026-12-04T01:00:00Z','headers':'{}'}
            result=backend.poll_pending('e',{'action':'wait_for_message','arguments':args})
            self.assertEqual(result['value']['_id'],'right')
        args['sender']='unknown'
        self.assertEqual(backend.poll_pending('e',{'action':'wait_for_message','arguments':args})['status'],'waiting')

class TimeoutAndSemanticTests(unittest.TestCase):
    def test_timeout_resumes_with_event_and_retains_late_reply(self):
        from tulga.adapters.workplace.agent import WorkplaceAgent
        from tests.test_hybrid_agent import FakeClient
        class Delayed(Backend):
            def list_capabilities(self):return [{'name':'read_file','description':'Read a file','inputs':{'path':'str'}}]
            def poll_pending(self,eid,pending):return {'status':'waiting'}
        b=Delayed();client=FakeClient([{'kind':'tool','name':'read_file','arguments':{'path':'/workspace/test'}},{'kind':'respond','text':'No response; clarification needed.'}])
        a=WorkplaceAgent(client,b,'Inspect',completion_contract={'required_actions':[]},wait_timeout_seconds=0)
        first=a.advance();self.assertEqual(first['status'],'waiting');self.assertEqual(len(client.prompts),1)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'timeout.json';a.save(path)
            a=WorkplaceAgent.restore(path,client,b);out=a.run_until_idle()
        self.assertEqual(out['status'],'completed');self.assertEqual(len(client.prompts),2)
        p=a.state.runtime.agent_state['__skills__']['pending'][first['execution_id']];self.assertEqual(p['status'],'timed_out')
        manager=a.state.runtime.agent_state['__event_manager__'];self.assertEqual(next(iter(manager['inbox'].values()))['event']['type'],'timer')
        self.assertFalse(a.receive_result(first['execution_id'],{'status':'completed','value':'late'}));self.assertIn('late:'+first['execution_id'],a.state.runtime.observations)
        self.assertEqual(a.state.runtime.frames['tau'].status,'completed')
    def test_semantic_assessment_blocks_before_completion(self):
        from tulga.adapters.workplace.agent import WorkplaceAgent
        from tests.test_hybrid_agent import FakeClient
        class Empty(Backend):
            def list_capabilities(self):return []
        class Verify:
            def verify(self,context):return {'status':'uncertain','reason':'missing source evidence'}
        a=WorkplaceAgent(FakeClient([{'kind':'respond','text':'Done'}]),Empty(),'Inspect',completion_contract={'required_actions':[]},semantic_verifier=Verify(),require_semantic=True)
        result=a.advance();self.assertEqual(result['status'],'blocked');self.assertEqual(a.state.runtime.frames['tau'].status,'active')
        self.assertEqual(a.state.runtime.agent_state['__semantic_assessments__'][0]['status'],'uncertain')
    def test_missing_required_verifier_blocks(self):
        from tulga.adapters.workplace.agent import WorkplaceAgent
        from tests.test_hybrid_agent import FakeClient
        class Empty(Backend):
            def list_capabilities(self):return []
        a=WorkplaceAgent(FakeClient([{'kind':'respond','text':'Done'}]),Empty(),'Inspect',completion_contract={'required_actions':[]},require_semantic=True)
        self.assertIn('verification required',a.advance()['reason'])
    def test_llm_assessment_is_bounded_and_recorded(self):
        from tulga.adapters.workplace.verification import LLMSemanticVerifier
        from tests.test_hybrid_agent import FakeClient
        verifier=LLMSemanticVerifier(FakeClient([{'status':'uncertain','reason':'not enough evidence'}]))
        self.assertEqual(verifier.verify({'goal':'Check report'})['status'],'uncertain');self.assertEqual(len(verifier.traces),1)
        with self.assertRaises(ValueError):LLMSemanticVerifier(FakeClient([]),max_context_chars=10).verify({'goal':'x'})

class SemanticEvidenceTests(unittest.TestCase):
    def test_verifier_receives_exact_output_and_explicit_evidence(self):
        from tulga.adapters.workplace.agent import WorkplaceAgent
        from tests.test_hybrid_agent import FakeClient
        class Instant(Backend):
            def list_capabilities(self):return [{'name':'read_file','description':'Read a file','inputs':{'path':'str'}}]
            def execute(self,name,args,eid):return {'status':'completed','value':{'content':'exact'}}
        class Verify:
            def verify(self,context):self.context=context;return {'status':'supported','reason':'evidence matches'}
        verifier=Verify();contract={'required_actions':[{'action':'read_file','arguments':{'path':'/workspace/test'}}]}
        a=WorkplaceAgent(FakeClient([{'kind':'tool','name':'read_file','arguments':{'path':'/workspace/test'}},{'kind':'respond','text':'Done'}]),Instant(),'Inspect',completion_contract=contract,semantic_verifier=verifier)
        a.advance();bid=next(iter(a.state.runtime.agent_state['__skills__']['pending'].values()))['binding'];contract['evidence_bindings']=[bid]
        out=a.advance();self.assertEqual(out['status'],'completed');self.assertEqual(out['semantic_completion'],'supported')
        self.assertEqual(verifier.context['output_evidence'][0]['value'],{'content':'exact'});self.assertEqual(verifier.context['relevant_evidence'][0]['value'],{'content':'exact'})

class SemanticBudgetTests(unittest.TestCase):
    def test_model_verifier_respects_persisted_budget(self):
        from tulga.adapters.workplace.agent import WorkplaceAgent
        from tulga.adapters.workplace.verification import LLMSemanticVerifier
        from tests.test_hybrid_agent import FakeClient
        class Empty(Backend):
            def list_capabilities(self):return []
        check_client=FakeClient([]);verifier=LLMSemanticVerifier(check_client)
        agent=WorkplaceAgent(FakeClient([{'kind':'respond','text':'Done'}]),Empty(),'Inspect',completion_contract={'required_actions':[]},semantic_verifier=verifier,require_semantic=True)
        agent.step_budget=1;result=agent.advance();self.assertEqual(result['status'],'blocked');self.assertIn('budget exhausted',result['reason']);self.assertEqual(len(check_client.prompts),0)

class TimeoutRaceTests(unittest.TestCase):
    def test_reply_wins_over_due_timeout_and_cancels_timer(self):
        from tulga.adapters.workplace.agent import WorkplaceAgent
        from tests.test_hybrid_agent import FakeClient
        class Reply(Backend):
            def list_capabilities(self):return [{'name':'read_file','description':'Read','inputs':{'path':'str'}}]
            def poll_pending(self,eid,pending):return {'status':'completed','value':{'content':'reply'}}
        a=WorkplaceAgent(FakeClient([{'kind':'tool','name':'read_file','arguments':{'path':'/workspace/a'}},{'kind':'respond','text':'done'}]),Reply(),'Inspect',completion_contract={'required_actions':[{'action':'read_file','arguments':{'path':'/workspace/a'}}]},wait_timeout_seconds=0)
        first=a.advance();self.assertEqual(first['status'],'waiting');self.assertEqual(a.run_until_idle()['status'],'completed')
        timer=next(iter(a.state.runtime.agent_state['__event_manager__']['timers'].values()));self.assertTrue(timer['cancelled'])
        self.assertEqual(a.state.runtime.agent_state['__skills__']['pending'][first['execution_id']]['status'],'completed')
    def test_llm_verifier_trace_is_saved_and_budget_charged(self):
        from tulga.adapters.workplace.agent import WorkplaceAgent
        from tulga.adapters.workplace.verification import LLMSemanticVerifier
        from tests.test_hybrid_agent import FakeClient
        class Empty(Backend):
            def list_capabilities(self):return []
        v=LLMSemanticVerifier(FakeClient([{'status':'supported','reason':'sufficient'}]))
        a=WorkplaceAgent(FakeClient([{'kind':'respond','text':'done'}]),Empty(),'Inspect',completion_contract={'required_actions':[]},semantic_verifier=v,require_semantic=True)
        self.assertEqual(a.advance()['status'],'completed');self.assertEqual(a.steps_used,2)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'state.json';a.save(path);data=json.loads(path.read_text())
        self.assertEqual(len(data['agent_state']['__semantic_verifier_traces__']),1)
