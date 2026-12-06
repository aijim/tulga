import json,tempfile,unittest
from pathlib import Path
from tulga.agent.model_client import ModelResponse
from tulga.adapters.workplace.event_agent import WorkplaceEventAgent
from tulga.runtime.unified import Action,InformationResolver,InformationRequirement,FreshnessPolicy

class Planner:
 def __init__(self):self.prompts=[]
 def complete(self,prompt):
  p=json.loads(prompt);self.prompts.append(p);ctx=p['context'];goal=ctx['goal'];observations=ctx.get('recent_observations',[]);unresolved=ctx.get('unresolved_bindings',[])
  if goal in ('ask A','ask B'):
   bid='answer_a' if goal=='ask A' else 'answer_b'
   if unresolved and not observations:decision={'kind':'execute_action','name':'request','arguments':{'recipient':goal[-1]},'intention_binding':bid}
   elif unresolved:
    obs=observations[-1];decision={'kind':'resolve_binding','binding_id':bid,'observation_id':obs['id'],'value':obs['event']['payload']['result']['value']['text']}
   else:decision={'kind':'complete_task'}
  elif goal=='read catalog':
   if not any(b['name']=='catalog' for b in ctx.get('bindings',[])):decision={'kind':'execute_action','name':'read_catalog','arguments':{'name':'catalog'},'bind_result_as':'catalog'}
   else:decision={'kind':'complete_task'}
  else:raise AssertionError(goal)
  return ModelResponse(json.dumps(decision),input_tokens=1,output_tokens=1)

class Backend:
 def __init__(self):self.actions=[];self.frames=[]
 def list_capabilities(self):return [{'name':'request','description':'Ask and wait','asynchronous':True,'inputs':{'recipient':'str'}},{'name':'read_catalog','execution_type':'mutable_read','description':'Read','inputs':{'name':'str'}}]
 def validate(self,name,args):
  spec=next(s for s in self.list_capabilities() if s['name']==name)
  if set(args)!=set(spec['inputs']):raise ValueError('invalid args')
  return dict(args)
 def activate_frame(self,fid):self.frames.append(fid)
 def execute(self,name,args,eid):
  self.actions.append({'id':eid,'name':name,'args':args})
  return {'status':'waiting','continuation':{'id':eid}} if name=='request' else {'status':'completed','value':{'price':12}}
 def poll_pending(self,eid,pending):return {'status':'waiting'}
 def snapshot_state(self):return {'actions':self.actions,'frames':self.frames}
 def restore_state(self,state):self.actions=state['actions'];self.frames=state['frames']

PLAN={'goal':'collect','tasks':[{'id':'a','goal':'ask A','outputs':[{'id':'answer_a','name':'A','data_type':'str'}]},{'id':'b','goal':'ask B','outputs':[{'id':'answer_b','name':'B','data_type':'str'}]},{'id':'catalog','goal':'read catalog'}],'final_outputs':['answer_a','answer_b']}

class EventWorkplaceTests(unittest.TestCase):
 def test_four_waiting_frames_restore_and_correlate_reverse_replies(self):
  class FourPlanner:
   def complete(self,prompt):
    ctx=json.loads(prompt)['context'];name=ctx['goal'].split()[-1];bid='answer_'+name
    if ctx.get('unresolved_bindings') and not ctx.get('recent_observations'):
     decision={'kind':'execute_action','name':'request','arguments':{'recipient':name},'intention_binding':bid}
    elif ctx.get('unresolved_bindings'):
     obs=ctx['recent_observations'][-1];decision={'kind':'resolve_binding','binding_id':bid,'observation_id':obs['id'],'value':obs['event']['payload']['result']['value']['text']}
    else:decision={'kind':'complete_task'}
    return ModelResponse(json.dumps(decision),input_tokens=1,output_tokens=1)
  names=('A','B','C','D');plan={'goal':'collect','tasks':[{'id':n,'goal':'ask '+n,'outputs':[{'id':'answer_'+n,'name':n,'data_type':'str'}]} for n in names],'final_outputs':['answer_'+n for n in names]}
  backend=Backend();agent=WorkplaceEventAgent(FourPlanner(),backend,timeout_seconds=None);agent.install_plan('collect',plan,budget=30)
  self.assertEqual(agent.run_until_idle()['waiting'],4)
  ids={p['arguments']['recipient']:eid for eid,p in agent._state()['pending'].items()}
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'snapshot';agent.save(path);backend=Backend();agent=WorkplaceEventAgent.restore(path,FourPlanner(),backend)
   for name in reversed(names):agent.receive_result(ids[name],{'status':'completed','value':{'text':'reply '+name}})
   agent.run_until_idle();self.assertEqual(agent.runtime.frames['task'].status,'completed')
   for name in names:self.assertEqual(agent.runtime.retrieve_binding('task','answer_'+name).value,'reply '+name)
   self.assertEqual(len(backend.actions),4)

 def test_waiting_siblings_progress_out_of_order_restore(self):
  b=Backend();a=WorkplaceEventAgent(Planner(),b,timeout_seconds=None);a.install_plan('collect',PLAN,budget=20)
  out=a.run_until_idle();self.assertEqual(out['waiting'],2);self.assertIsNone(a._state()['resource_lease']);self.assertEqual(a.runtime.frames['task__catalog'].status,'completed')
  self.assertEqual([x['name'] for x in b.actions],['request','request','read_catalog']);pending=a._state()['pending'];ids={x['arguments']['recipient']:k for k,x in pending.items()};self.assertEqual(a.runtime.frames['task__a'].status,'waiting')
  self.assertEqual(a._state()['frame_actions']['task__a'],[ids['A']]);self.assertEqual(a._state()['frame_actions']['task__b'],[ids['B']])
  timeline=a._state()['timeline'];wait_a=next(i for i,x in enumerate(timeline) if x['event']=='waiting' and x['frame']=='task__a');catalog_start=next(i for i,x in enumerate(timeline) if x['event']=='action_started' and x['frame']=='task__catalog');self.assertLess(wait_a,catalog_start)
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'snapshot';a.save(p);b=Backend();a=WorkplaceEventAgent.restore(p,Planner(),b)
   self.assertEqual(a.runtime.agent_state['task']['remaining'],16)
   result={'status':'completed','value':{'text':'reply B'}};self.assertTrue(a.receive_result(ids['B'],result));self.assertFalse(a.receive_result(ids['B'],result))
   a.run_until_idle();self.assertEqual(a.runtime.frames['task__b'].status,'completed');self.assertEqual(a.runtime.frames['task__a'].status,'waiting')
   a.receive_result(ids['A'],{'status':'completed','value':{'text':'reply A'}});a.run_until_idle()
   self.assertEqual(a.runtime.frames['task'].status,'completed');self.assertEqual(a.runtime.retrieve_binding('task','answer_a').value,'reply A');self.assertEqual(a.runtime.retrieve_binding('task','answer_b').value,'reply B')
   self.assertEqual([x['name'] for x in b.actions],['request','request','read_catalog'])
   self.assertIn('result:'+ids['A'],[x['event_id'] for x in a._state()['frame_queues']['task__a']]);self.assertIn('result:'+ids['B'],[x['event_id'] for x in a._state()['frame_queues']['task__b']])
 def test_async_requires_binding_before_side_effect(self):
  from tulga.runtime.unified.agent import HybridAgent
  b=Backend();a=WorkplaceEventAgent(Planner(),b);a.install_plan('collect',PLAN,budget=20);agent=HybridAgent(a.runtime,a.app.planners['task'],'task')
  with self.assertRaisesRegex(ValueError,'requires a future'):agent.execute_decision('task__a',{'kind':'execute_action','name':'request','arguments':{'recipient':'A'}})
  self.assertEqual(b.actions,[])
 def test_shared_snapshot_in_siblings_and_fresh_is_never_replaced(self):
  b=Backend();a=WorkplaceEventAgent(Planner(),b);a.install_plan('collect',PLAN,budget=20);r=a.runtime
  calls=[];r.registry.register(Action('source',lambda:(calls.append(1) or {'x':1}),{},'dict',execution_type='mutable_read',cache_enabled=True,implementation_version='1'))
  auth={'environment':'e','tenant':'t','account':'a','principal':'p','permissions':['read'],'source':'s'};resolver=InformationResolver(r)
  resolver.create_requirement(InformationRequirement('r1','shared','dict','task__a',FreshnessPolicy('fresh'),['s']));r.create_binding('task__a',{'id':'shared_a','name':'shared','data_type':'dict'});resolver.resolve('task__a','r1','source',{},'shared_a',auth);ref=r.store._bindings['shared_a'].data_ref
  resolver.create_requirement(InformationRequirement('r2','shared','dict','task__b',FreshnessPolicy('snapshot',snapshot_data_ref=ref),['s']));r.create_binding('task__b',{'id':'shared_b','name':'shared','data_type':'dict'});resolver.bind_existing('task__b','r2',ref,'shared_b',auth)
  self.assertEqual(r.store._bindings['shared_b'].data_ref,ref);self.assertEqual(calls,[1])
  resolver.create_requirement(InformationRequirement('r3','fresh','dict','task__b',FreshnessPolicy('fresh'),['s']));r.create_binding('task__b',{'id':'fresh_b','name':'fresh','data_type':'dict'})
  with self.assertRaisesRegex(ValueError,'world observation'):resolver.bind_existing('task__b','r3',ref,'fresh_b',auth)
  resolver.resolve('task__b','r3','source',{},'fresh_b',auth);self.assertEqual(calls,[1,1])

 def test_timeout_is_correlated_and_late_reply_is_retained(self):
  class TimeoutPlanner(Planner):
   def complete(self,prompt):
    p=json.loads(prompt);ctx=p['context'];obs=ctx.get('recent_observations',[])
    if not obs:d={'kind':'execute_action','name':'request','arguments':{'recipient':'A'},'intention_binding':'answer_a'}
    else:d={'kind':'fail_task','reason':'No reply'}
    return ModelResponse(json.dumps(d))
  plan={'goal':'wait','tasks':[{'id':'a','goal':'ask A','outputs':[{'id':'answer_a','name':'answer','data_type':'str'}]}]}
  b=Backend();a=WorkplaceEventAgent(TimeoutPlanner(),b,timeout_seconds=0);a.install_plan('wait',plan,budget=8);a.run_until_idle();eid=next(iter(a._state()['pending']));a.run_until_idle()
  self.assertEqual(a._state()['pending'][eid]['result']['status'],'failed');self.assertEqual(a.runtime.frames['task__a'].status,'cancelled')
  self.assertFalse(a.receive_result(eid,{'status':'completed','value':{'text':'late'}}));self.assertEqual(a.runtime.retrieve_observation('late:'+eid)['result']['value']['text'],'late')

 def test_multiple_results_are_buffered_without_overwriting(self):
  backend=Backend();a=WorkplaceEventAgent(Planner(),backend,timeout_seconds=None);a.install_plan('collect',PLAN,budget=20);a.run_until_idle()
  ids={x['arguments']['recipient']:k for k,x in a._state()['pending'].items()}
  a.receive_result(ids['B'],{'status':'completed','value':{'text':'B'}})
  a.receive_result(ids['A'],{'status':'completed','value':{'text':'A'}})
  a.run_until_idle();self.assertEqual(a.runtime.frames['task'].status,'completed')
  self.assertEqual(a.runtime.retrieve_binding('task','answer_a').value,'A');self.assertEqual(a.runtime.retrieve_binding('task','answer_b').value,'B')
  self.assertEqual(a._state()['frame_queues']['task__a'][0]['status'],'presented');self.assertEqual(a._state()['frame_queues']['task__b'][0]['status'],'presented')

 def test_unroutable_wait_is_rejected_before_suspension(self):
  from tulga.runtime.unified.agent import HybridAgent
  a=WorkplaceEventAgent(Planner(),Backend());a.install_plan('collect',PLAN,budget=20);worker=HybridAgent(a.runtime,a.app.planners['task'],'task')
  with self.assertRaisesRegex(ValueError,'event_type'):worker.execute_decision('task__a',{'kind':'suspend_task','condition':{'type':'user_reply'}})
  with self.assertRaisesRegex(ValueError,'matching pending action'):worker.execute_decision('task__a',{'kind':'suspend_task','condition':{'event_type':'tool_result','source':'workplace'}})
  self.assertEqual(a.runtime.frames['task__a'].status,'active')

class BrowserFrameTests(unittest.TestCase):
 def test_frame_contexts_and_urls_survive_restore(self):
  from tulga.adapters.workplace.browser_backend import BrowserBackend
  class Page:
   def __init__(self):self.url='about:blank'
   def goto(self,url,**kw):self.url=url
  class Context:
   def __init__(self,state):self.state=dict(state);self.closed=False
   def storage_state(self):return dict(self.state)
   def route(self,*args):pass
   def new_page(self):return Page()
   def close(self):self.closed=True
  class Browser:
   def new_context(self,storage_state=None):return Context(storage_state or {})
  b=BrowserBackend.__new__(BrowserBackend);b.browser=Browser();base=Context({'cookie':'same-principal'});b.contexts={'__default__':base};b.context=base;b.page=base.new_page();b.pages={'__default__':b.page};b.active_frame='__default__'
  b.activate_frame('one');b.page.goto('http://the-agent-company.com:8092/a');b.context.state['cookie']='one'
  b.activate_frame('two');b.page.goto('http://the-agent-company.com:3000/b');b.context.state['cookie']='two'
  self.assertNotEqual(b.contexts['one'].state,b.contexts['two'].state);state=b.snapshot_state();b.restore_state(state)
  b.activate_frame('one');self.assertTrue(b.page.url.endswith('/a'));self.assertEqual(b.context.state['cookie'],'one')
  b.activate_frame('two');self.assertTrue(b.page.url.endswith('/b'));self.assertEqual(b.context.state['cookie'],'two')

class SharedObservedInformationTests(unittest.TestCase):
 def test_fresh_workplace_observation_can_be_shared_without_repeating_read(self):
  b=Backend();a=WorkplaceEventAgent(Planner(),b,timeout_seconds=None);a.install_plan('collect',PLAN,budget=20);a.run_until_idle(max_steps=3)
  self.assertEqual(a.runtime.frames['task__a'].status,'waiting');self.assertEqual(a.runtime.frames['task__b'].status,'waiting')
  bindings=a.runtime.find_bindings('task__catalog');original=next(x for x in bindings if x.name=='catalog')
  observation_event=next(e for e in a.runtime.frames['task__catalog'].history if e['kind']=='observation_received')
  self.assertEqual(a.runtime.retrieve_observation(observation_event['data']['observation_id'])['value']['price'],12)
  self.assertIn(observation_event['data']['observation_id'],[item['event_id'] for item in a._state()['frame_queues']['task__catalog']])
  auth={'environment':'e','tenant':'t','account':'a','principal':'p','permissions':['read'],'source':'s'};resolver=InformationResolver(a.runtime)
  ref=a.publish_observation('task__catalog',original.id,auth)
  receipt_key=next(k for k,v in a.runtime.receipts.items() if v['signature'].get('output_binding')==original.id)
  self.assertNotIn('result',a.runtime.receipts[receipt_key]);self.assertEqual(a.runtime.receipts[receipt_key]['result_ref'],ref)
  self.assertEqual(a.runtime.execute_action('task__catalog','read_catalog',{'name':'catalog'},original.id,idempotency_key=receipt_key),original.value)
  ids={p['arguments']['recipient']:eid for eid,p in a._state()['pending'].items()};a.receive_result(ids['B'],{'status':'completed','value':{'text':'reply B'}});a._route()
  resolver.create_requirement(InformationRequirement('shared_req','Catalog','dict','task__b',FreshnessPolicy('snapshot',snapshot_data_ref=ref),['s']))
  a.runtime.create_binding('task__b',{'id':'shared_b','name':'catalog','data_type':'dict'})
  result=a.bind_existing_information('task__b','shared_req',ref,'shared_b',auth)
  self.assertEqual(result['value']['price'],12);self.assertEqual(a.runtime.store._bindings[original.id].data_ref,ref);self.assertEqual(a.runtime.store._bindings['shared_b'].data_ref,ref)
  self.assertEqual([x['name'] for x in b.actions].count('read_catalog'),1)
  self.assertEqual(resolver.state['decisions'][-1]['outcome'],'explicit_memory_retrieval')
  a.runtime.complete_task('task__catalog',[]);self.assertEqual(resolver.get_data(ref,auth),original.value)
  with tempfile.TemporaryDirectory() as directory:
   path=Path(directory)/'shared-snapshot';a.save(path);restored=WorkplaceEventAgent.restore(path,Planner(),Backend())
   self.assertEqual(restored.runtime.retrieve_binding('task__b','shared_b').value,result)
   self.assertEqual(restored.runtime.store._bindings['shared_b'].data_ref,ref)
   self.assertEqual(restored.runtime.receipts[receipt_key]['result_ref'],ref)

class ClarificationSchedulingTests(unittest.TestCase):
 def test_clarification_waits_without_spinning_and_other_frame_completes(self):
  class Clarifier(Planner):
   def complete(self,prompt):
    p=json.loads(prompt);ctx=p['context'];goal=ctx['goal']
    if goal=='ask A':
     obs=ctx.get('recent_observations',[]);unresolved=ctx.get('unresolved_bindings',[])
     if unresolved and not obs:d={'kind':'request_clarification','question':'What value?'}
     elif unresolved:d={'kind':'resolve_binding','binding_id':'answer_a','observation_id':obs[-1]['id'],'value':obs[-1]['event']['payload']['text']}
     else:d={'kind':'complete_task'}
     self.prompts.append(p);return ModelResponse(json.dumps(d))
    return super().complete(prompt)
  plan={'goal':'collect','tasks':[{'id':'a','goal':'ask A','outputs':[{'id':'answer_a','name':'A','data_type':'str'}]},{'id':'catalog','goal':'read catalog'}],'final_outputs':['answer_a']}
  client=Clarifier();a=WorkplaceEventAgent(client,Backend());a.install_plan('collect',plan,budget=12);a.run_until_idle()
  self.assertEqual(a.runtime.frames['task__a'].status,'waiting');self.assertEqual(a.runtime.frames['task__catalog'].status,'completed')
  count=len(client.prompts);a.run_until_idle();self.assertEqual(len(client.prompts),count)
  sid=next(sid for sid,s in a.app.manager.state['subscriptions'].items() if s['frame_id']=='task__a')
  a.receive_event({'id':'reply','type':'user_correction','timestamp':'2026-01-01T00:00:00+00:00','source':'user','payload':{'text':'value'},'correlation_id':sid})
  a.run_until_idle();self.assertEqual(a.runtime.frames['task'].status,'completed');self.assertEqual(a.runtime.retrieve_binding('task','answer_a').value,'value')

class EventProcessRestartTests(unittest.TestCase):
 def test_multiple_waits_survive_distinct_processes(self):
  import subprocess,sys
  script=r'''
import json,os,sys
from tulga.adapters.workplace.event_agent import WorkplaceEventAgent
from tests.test_workplace_event_agent import Planner,Backend,PLAN
path=sys.argv[2]
if sys.argv[1]=='start':
 a=WorkplaceEventAgent(Planner(),Backend(),timeout_seconds=None);a.install_plan('collect',PLAN,budget=20);a.run_until_idle();a.save(path);print(json.dumps({'pid':os.getpid(),'waiting':sum(x['status']=='waiting' for x in a._state()['pending'].values())}))
else:
 a=WorkplaceEventAgent.restore(path,Planner(),Backend());ids={p['arguments']['recipient']:k for k,p in a._state()['pending'].items()}
 for who in ('B','A'):a.receive_result(ids[who],{'status':'completed','value':{'text':who}})
 a.run_until_idle();print(json.dumps({'pid':os.getpid(),'status':a.runtime.frames['task'].status,'a':a.runtime.retrieve_binding('task','answer_a').value,'b':a.runtime.retrieve_binding('task','answer_b').value,'actions':len(a.backend.actions),'budget':a.runtime.agent_state['task']['remaining']}))
'''
  with tempfile.TemporaryDirectory() as directory:
   path=str(Path(directory)/'snapshot');first=subprocess.run([sys.executable,'-c',script,'start',path],capture_output=True,text=True,check=True);second=subprocess.run([sys.executable,'-c',script,'resume',path],capture_output=True,text=True,check=True)
   x=json.loads(first.stdout);y=json.loads(second.stdout);self.assertNotEqual(x['pid'],y['pid']);self.assertEqual(x['waiting'],2);self.assertEqual(y['status'],'completed');self.assertEqual((y['a'],y['b']),('A','B'));self.assertEqual(y['actions'],3);self.assertGreaterEqual(y['budget'],0)

class CorrelationSafetyTests(unittest.TestCase):
 def test_wrong_frame_subscription_cannot_receive_action_result(self):
  from tulga.runtime.unified import TaskRuntime
  from tulga.runtime.unified.events import Event,EventManager
  r=TaskRuntime();r.create_task('a',task_id='a');r.create_task('b',task_id='b');m=EventManager(r)
  m.subscribe('wrong','b','tool_result',{'correlation_id':'exec'});m.receive(Event('e','tool_result','2026-01-01T00:00:00+00:00','workplace',{},correlation_id='exec',task_id='a'));m.process_pending()
  self.assertEqual(r.frames['b'].status,'waiting');self.assertEqual(m.state['inbox']['e']['status'],'unmatched')
 def test_overlapping_same_sender_is_rejected_before_second_send(self):
  from tulga.runtime.unified.agent import HybridAgent
  class ReplyBackend:
   def __init__(self):self.sent=[]
   def list_capabilities(self):return [{'name':'request','description':'Send and wait','asynchronous':True,'inputs':{'room_id':'str','sender':'str'}}]
   def validate(self,name,args):return args
   def activate_frame(self,frame):pass
   def execute(self,name,args,eid):self.sent.append(eid);return {'status':'waiting'}
  b=ReplyBackend();a=WorkplaceEventAgent(Planner(),b);a.install_plan('collect',PLAN,budget=20);worker=HybridAgent(a.runtime,a.app.planners['task'],'task')
  a._activate('task__a');first=worker.execute_decision('task__a',{'kind':'execute_action','name':'request','arguments':{'room_id':'room','sender':'person'},'intention_binding':'answer_a'})
  a._activate('task__b')
  with self.assertRaisesRegex(ValueError,'ambiguous'):worker.execute_decision('task__b',{'kind':'execute_action','name':'request','arguments':{'room_id':'room','sender':'person'},'intention_binding':'answer_b'})
  self.assertEqual(len(b.sent),1);self.assertEqual(first['subscribe']['correlation_id'],b.sent[0])

class CancellationTests(unittest.TestCase):
 def test_cancelled_wait_is_not_polled_or_silently_discarded(self):
  class CountBackend(Backend):
   def __init__(self):super().__init__();self.polled=[]
   def poll_pending(self,eid,pending):self.polled.append(eid);return {'status':'waiting'}
  b=CountBackend();a=WorkplaceEventAgent(Planner(),b,timeout_seconds=None);a.install_plan('collect',PLAN,budget=20);a.run_until_idle()
  ids={p['arguments']['recipient']:eid for eid,p in a._state()['pending'].items()};a.runtime.cancel_task('task__a','cancelled');a.run_until_idle()
  self.assertNotIn(ids['A'],b.polled);self.assertEqual(a._state()['pending'][ids['A']]['status'],'cancelled')
  self.assertFalse(a.receive_result(ids['A'],{'status':'completed','value':{'text':'late'}}));self.assertEqual(a.runtime.retrieve_observation('late:'+ids['A'])['result']['value']['text'],'late')

class IncrementalSnapshotTests(unittest.TestCase):
 def test_pending_action_is_saved_before_next_frame_crashes(self):
  class Crash(Backend):
   def execute(self,name,args,eid):
    if name=='request' and args['recipient']=='B':raise SystemExit('process interrupted')
    return super().execute(name,args,eid)
  a=WorkplaceEventAgent(Planner(),Crash(),timeout_seconds=None);a.install_plan('collect',PLAN,budget=20)
  with tempfile.TemporaryDirectory() as directory:
   path=Path(directory)/'snapshot'
   with self.assertRaises(SystemExit):a.run_until_idle(snapshot_path=path)
   restored=WorkplaceEventAgent.restore(path,Planner(),Backend())
   self.assertEqual(restored.runtime.frames['task__a'].status,'waiting');self.assertEqual(len(restored._state()['pending']),1)
   self.assertEqual(restored.runtime.agent_state['task']['remaining'],19)

class SyncObservationTests(unittest.TestCase):
 def test_synchronous_result_has_frame_local_evidence_for_required_output(self):
  class OutputPlanner(Planner):
   def complete(self,prompt):
    p=json.loads(prompt);ctx=p['context'];obs=ctx.get('recent_observations',[]);unresolved=ctx.get('unresolved_bindings',[])
    if not obs:d={'kind':'execute_action','name':'read_catalog','arguments':{'name':'catalog'}}
    elif unresolved:d={'kind':'resolve_binding','binding_id':'catalog_out','observation_id':obs[-1]['id'],'value':obs[-1]['value']}
    else:d={'kind':'complete_task'}
    return ModelResponse(json.dumps(d))
  plan={'goal':'read','tasks':[{'id':'catalog','goal':'read','outputs':[{'id':'catalog_out','name':'catalog','data_type':'dict'}]}],'final_outputs':['catalog_out']}
  a=WorkplaceEventAgent(OutputPlanner(),Backend());a.install_plan('read',plan,budget=10);a.run_until_idle()
  self.assertEqual(a.runtime.frames['task'].status,'completed');self.assertEqual(a.runtime.retrieve_binding('task','catalog_out').value,{'price':12})

class AutomaticObservationPublicationTests(unittest.TestCase):
 def test_authorized_read_is_published_without_model_or_second_read(self):
  auth={'environment':'e','tenant':'t','account':'a','principal':'p','permissions':['read'],'source':'s'}
  b=Backend();a=WorkplaceEventAgent(Planner(),b,timeout_seconds=None,observation_authorizations={'read_catalog':auth});a.install_plan('collect',PLAN,budget=20);a.run_until_idle(max_steps=3)
  binding=next(x for x in a.runtime.find_bindings('task__catalog') if x.name=='catalog')
  self.assertEqual(binding.storage,'shared');self.assertEqual(binding.value['value']['price'],12);self.assertEqual([x['name'] for x in b.actions].count('read_catalog'),1)
  self.assertEqual(len(a._state()['published']),1);self.assertEqual(a._state()['publication_failures'],{})
  self.assertEqual(len(a.runtime.agent_state['__information__']['acquisitions']),1)
  with tempfile.TemporaryDirectory() as directory:
   path=Path(directory)/'snapshot';a.save(path);restored=WorkplaceEventAgent.restore(path,Planner(),Backend())
   self.assertEqual(restored.runtime.retrieve_binding('task__catalog',binding.id).data_ref,binding.data_ref)
   self.assertIn('read_catalog',restored._state()['observation_authorizations'])

class FreshWorldObservationTests(unittest.TestCase):
 def test_publishing_does_not_cache_repeated_native_reads(self):
  auth={'environment':'e','tenant':'t','account':'a','principal':'p','permissions':['read'],'source':'s'}
  plan={'goal':'observe','tasks':[{'id':'one','goal':'read catalog'},{'id':'two','goal':'read catalog'}]}
  b=Backend();a=WorkplaceEventAgent(Planner(),b,observation_authorizations={'read_catalog':auth});a.install_plan('observe',plan,budget=10);a.run_until_idle()
  self.assertEqual([x['name'] for x in b.actions],['read_catalog','read_catalog']);self.assertEqual(len(a._state()['published']),2)
  self.assertEqual(a.runtime.frames['task'].status,'completed')

class ResourceLeaseTests(unittest.TestCase):
 def test_failed_action_releases_resource_lease(self):
  class FailBackend(Backend):
   def execute(self,name,args,eid):
    if name=='read_catalog':raise RuntimeError('tool unavailable')
    return super().execute(name,args,eid)
  a=WorkplaceEventAgent(Planner(),FailBackend(),timeout_seconds=None);a.install_plan('collect',PLAN,budget=10);a.run_until_idle()
  self.assertIsNone(a._state()['resource_lease']);self.assertTrue(any(x.get('event')=='action_failed' for x in a._state()['timeline']))
