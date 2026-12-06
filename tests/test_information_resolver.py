import tempfile,threading,time,unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from tulga.runtime.unified.core import TaskRuntime,Action,ActionRegistry
from tulga.runtime.unified.information import InformationResolver,InformationRequirement,FreshnessPolicy

AUTH={'environment':'test','tenant':'t','account':'acct','principal':'u','permissions':['catalog.read'],'source':'official'}
NOW=datetime.now(timezone.utc)
class InformationTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.count=[];self.value={'version':'v1','items':['item']};self.now=NOW
  def fetch():self.count.append(1);return dict(self.value)
  self.registry=ActionRegistry();self.registry.register(Action('catalog',fetch,{},'dict',execution_type='mutable_read',cache_enabled=True,implementation_version='1',source_version=lambda x:x['version'],revalidate=lambda:self.value['version']))
  self.r=TaskRuntime(self.registry);self.r.enable_artifacts(self.tmp.name,threshold=0);self.r.create_task('root',task_id='root');self.r.create_subtask('root','one',task_id='one');self.r.create_subtask('root','two',task_id='two');self.resolver=InformationResolver(self.r,lambda:self.now)
 def req(self,frame,name,mode='max_age',**kw):
  self.resolver.create_requirement(InformationRequirement(name,'Catalog','dict',frame,FreshnessPolicy(mode,**kw),['official']));self.r.create_binding(frame,{'id':'b_'+name,'name':'catalog','data_type':'dict'});return 'b_'+name
 def acquire(self,frame,name,auth=AUTH):return self.resolver.resolve(frame,name,'catalog',{},'b_'+name,auth)
 def test_shared_binding_integrity_and_restore(self):
  self.req('one','r1',max_age_seconds=3600);self.req('two','r2',max_age_seconds=3600)
  self.assertEqual(self.acquire('one','r1'),self.acquire('two','r2'));self.assertEqual(len(self.count),1)
  a=self.r.store._bindings['b_r1'];b=self.r.store._bindings['b_r2'];self.assertEqual(a.data_ref,b.data_ref);self.assertEqual(a.storage,'shared')
  obj=self.resolver.state['objects'][a.data_ref];self.assertEqual(obj['storage'],'artifact')
  path=Path(self.tmp.name)/'snapshot.json';self.r.save(path);restored=TaskRuntime.load(path,self.registry)
  self.assertEqual(restored.retrieve_binding('one','b_r1').value,self.value);self.assertEqual(InformationResolver(restored).get_data(a.data_ref,AUTH),self.value)
  denied={**AUTH,'principal':'other'}
  with self.assertRaises(PermissionError):InformationResolver(restored).get_data(a.data_ref,denied)
  restored.complete_task('one',[]);self.assertEqual(InformationResolver(restored).get_data(a.data_ref,AUTH),self.value)
 def test_expiry_fresh_and_versions(self):
  self.req('one','a',max_age_seconds=10);self.acquire('one','a');self.now+=timedelta(seconds=11)
  self.value={'version':'v2','items':['changed']};self.req('two','b',max_age_seconds=10);self.assertEqual(self.acquire('two','b')['version'],'v2');self.assertEqual(len(self.count),2)
  self.req('two','fresh','fresh');self.acquire('two','fresh');self.assertEqual(len(self.count),3)
  self.req('one','v','revalidate');self.acquire('one','v');self.assertEqual(len(self.count),3)
  self.value={'version':'v3','items':['next']};self.req('two','v2','revalidate');self.assertEqual(self.acquire('two','v2')['version'],'v3');self.assertEqual(len(self.count),4)
 def test_snapshot_keeps_prior_version(self):
  self.req('one','first',max_age_seconds=60);self.acquire('one','first');self.req('one','snap','snapshot');self.acquire('one','snap');ref=self.r.store._bindings['b_snap'].data_ref
  self.value={'version':'v2','items':[]};self.req('two','fresh','fresh');self.acquire('two','fresh')
  self.r.create_binding('one',{'id':'second','name':'snapshot again','data_type':'dict'});value=self.resolver.resolve('one','snap','catalog',{},'second',AUTH)
  self.assertEqual(value['version'],'v1');self.assertEqual(self.r.store._bindings['second'].data_ref,ref)
 def test_authorization_prevents_cross_principal_hit(self):
  self.req('one','one',max_age_seconds=30);self.acquire('one','one');self.req('two','two',max_age_seconds=30)
  self.acquire('two','two',{**AUTH,'principal':'other'});self.assertEqual(len(self.count),2)
  with self.assertRaises(PermissionError):self.resolver.resolve('two','one','catalog',{},'b_two',AUTH)
 def test_concurrent_reads_are_deduplicated_in_process(self):
  self.req('one','one',max_age_seconds=30);self.req('two','two',max_age_seconds=30);barrier=threading.Barrier(2);errors=[]
  def run(frame,req):
   try:barrier.wait();self.acquire(frame,req)
   except Exception as e:errors.append(e)
  threads=[threading.Thread(target=run,args=x) for x in [('one','one'),('two','two')]]
  for t in threads:t.start()
  for t in threads:t.join()
  self.assertEqual(errors,[]);self.assertEqual(len(self.count),1)
 def test_immutable_exact_version(self):
  self.registry.register(Action('immutable',lambda:{'version':'v1'}, {},'dict',execution_type='immutable_read',cache_enabled=True,implementation_version='1',source_version=lambda x:x['version']))
  for frame,rid in [('one','i1'),('two','i2')]:
   self.req(frame,rid,'immutable',required_version='v1');self.resolver.resolve(frame,rid,'immutable',{},'b_'+rid,AUTH)
  self.assertEqual(self.r.store._bindings['b_i1'].data_ref,self.r.store._bindings['b_i2'].data_ref)
 def test_inventory_is_bounded_and_does_not_revalidate(self):
  self.req('one','one',max_age_seconds=30);self.acquire('one','one');self.req('two','two',max_age_seconds=30)
  info=self.resolver.inventory('two','two','catalog',{},AUTH);self.assertEqual(info['status'],'available');self.assertNotIn('items',str(info));self.assertEqual(len(self.count),1)
  ctx=self.r.build_context('two','plan',information_access=[{'requirement_id':'two','action':'catalog','arguments':{},'authorization':AUTH}]);self.assertEqual(ctx['available_information'][0]['status'],'available')
 def test_mutations_and_unknown_never_cache(self):
  calls=[];self.registry.register(Action('mutate',lambda:(calls.append(1) or {'ok':True}),{},'dict',execution_type='external_mutation'))
  for rid in ('m1','m2'):
   self.req('one',rid,'fresh');self.r.execute_action('one','mutate',{},'b_'+rid)
  self.assertEqual(len(calls),2)
  with self.assertRaises(ValueError):self.r.execute_action('one','mutate',{},information_requirement='m1',authorization=AUTH)
  self.assertEqual(len(calls),2)
  with self.assertRaises(ValueError):Action('bad',lambda:None,{},'json',execution_type='external_mutation',cache_enabled=True,implementation_version='1')

 def test_execute_action_shared_results_and_idempotency(self):
  self.req('one','a',max_age_seconds=3600);self.req('two','b',max_age_seconds=3600)
  value=self.r.execute_action('one','catalog',{},'b_a',information_requirement='a',authorization=AUTH,idempotency_key='one-exec')
  self.assertEqual(value,self.r.execute_action('two','catalog',{},'b_b',information_requirement='b',authorization=AUTH));self.assertEqual(len(self.count),1)
  self.assertEqual(self.r.execute_action('one','catalog',{},'b_a',information_requirement='a',authorization=AUTH,idempotency_key='one-exec'),value)
  with self.assertRaises(ValueError):self.r.execute_action('one','catalog',{},'b_a',information_requirement='a',authorization={**AUTH,'principal':'other'},idempotency_key='one-exec')
 def test_explicit_historical_snapshot_and_isolation(self):
  self.req('one','source',max_age_seconds=30);self.acquire('one','source');ref=self.r.store._bindings['b_source'].data_ref
  self.value={'version':'v2','items':['changed']};self.req('two','fresh','fresh');self.acquire('two','fresh')
  self.req('two','historical','snapshot',snapshot_data_ref=ref);self.assertEqual(self.acquire('two','historical')['version'],'v1')
  self.req('two','denied','snapshot',snapshot_data_ref=ref)
  with self.assertRaisesRegex(ValueError,'unavailable or unauthorized'):self.acquire('two','denied',{**AUTH,'principal':'other'})
 def test_failures_and_invalid_immutable_contract_do_not_cache(self):
  calls=[]
  def bad():calls.append(1);raise RuntimeError('unavailable')
  self.registry.register(Action('bad',bad,{},'dict',execution_type='mutable_read',cache_enabled=True,implementation_version='1'))
  self.req('one','bad',max_age_seconds=10)
  with self.assertRaises(RuntimeError):self.resolver.resolve('one','bad','bad',{},'b_bad',AUTH)
  self.assertEqual(self.resolver.state['acquisitions'][-1]['status'],'failed');self.assertEqual(self.r.store._bindings['b_bad'].resolution,'unresolved')
  self.req('two','immutable_bad','immutable',required_version='v1')
  with self.assertRaisesRegex(ValueError,'immutable read'):self.resolver.resolve('two','immutable_bad','bad',{},'b_immutable_bad',AUTH)
  self.assertEqual(len(calls),1)
 def test_neural_cache_requires_model_and_prompt_versions(self):
  with self.assertRaisesRegex(ValueError,'model and prompt'):Action('n',lambda:None,{},'json',execution_type='neural_inference',cache_enabled=True,implementation_version='1')

 def test_artifact_tampering_is_detected(self):
  self.req('one','one',max_age_seconds=30);self.acquire('one','one');ref=self.r.store._bindings['b_one'].data_ref
  obj=self.resolver.state['objects'][ref];(Path(self.tmp.name)/(obj['artifact_ref'][7:]+'.json')).write_text('{}')
  with self.assertRaisesRegex(ValueError,'integrity'):self.r.retrieve_binding('one','b_one')
 def test_source_and_environment_are_part_of_request_identity(self):
  self.req('one','one',max_age_seconds=30);self.acquire('one','one');self.req('two','two',max_age_seconds=30)
  self.acquire('two','two',{**AUTH,'environment':'other'});self.assertEqual(len(self.count),2)
  self.req('two','three',max_age_seconds=30)
  with self.assertRaises(PermissionError):self.acquire('two','three',{**AUTH,'source':'unapproved'})

 def test_related_history_requires_parent_grant_and_survives_restore(self):
  self.r._event('one','observation',{'detail':'evidence'})
  self.r.complete_task('one',[])
  with self.assertRaises(PermissionError):self.r.retrieve_archived_history('two','one')
  self.r.grant_related_history('root','one','two')
  self.assertTrue(any(e['kind']=='observation' for e in self.r.retrieve_archived_history('two','one')))
  path=Path(self.tmp.name)/'history_snapshot.json';self.r.save(path);restored=TaskRuntime.load(path,self.registry)
  self.assertTrue(any(e['kind']=='observation' for e in restored.retrieve_archived_history('two','one')))
 def test_revalidation_failure_forces_fresh_acquisition(self):
  self.req('one','initial',max_age_seconds=30);self.acquire('one','initial')
  action=self.registry.actions['catalog'];action.revalidate=lambda:(_ for _ in ()).throw(RuntimeError('offline'))
  self.req('two','check','revalidate');self.acquire('two','check')
  self.assertEqual(len(self.count),2);self.assertTrue(any(x['outcome']=='revalidation_failed' for x in self.resolver.state['decisions']))

 def test_concurrent_fresh_requests_do_not_coalesce(self):
  self.req('one','a','fresh');self.req('two','b','fresh');barrier=threading.Barrier(2);errors=[]
  def run(frame,req):
   try:barrier.wait();self.acquire(frame,req)
   except Exception as exc:errors.append(exc)
  threads=[threading.Thread(target=run,args=x) for x in [('one','a'),('two','b')]]
  for thread in threads:thread.start()
  for thread in threads:thread.join()
  self.assertEqual(errors,[]);self.assertEqual(len(self.count),2)
  self.assertNotEqual(self.r.store._bindings['b_a'].data_ref,self.r.store._bindings['b_b'].data_ref)
 def test_snapshot_mode_does_not_implicitly_select_old_object(self):
  self.req('one','old',max_age_seconds=60);self.acquire('one','old');self.value={'version':'v2','items':['new']}
  self.req('two','snapshot','snapshot');self.assertEqual(self.acquire('two','snapshot')['version'],'v2');self.assertEqual(len(self.count),2)

 def test_application_does_not_treat_information_store_as_task(self):
  from tulga.runtime.unified.application import StatefulAgent
  self.req('one','r',max_age_seconds=60);self.acquire('one','r')
  app=StatefulAgent(lambda:object(),runtime=self.r)
  self.assertNotIn('__information__',app.planners)

 def test_different_acquisitions_can_run_without_waiting_on_each_other(self):
  barrier=threading.Barrier(2);errors=[]
  def fetch(key):barrier.wait(timeout=2);return {'key':key}
  self.registry.register(Action('independent',fetch,{'key':'str'},'dict',execution_type='mutable_read',cache_enabled=True,implementation_version='1'))
  self.req('one','independent1',max_age_seconds=60);self.req('two','independent2',max_age_seconds=60)
  def call(frame,req,key):
   try:self.resolver.resolve(frame,req,'independent',{'key':key},'b_'+req,AUTH)
   except Exception as exc:errors.append(exc)
  threads=[threading.Thread(target=call,args=x) for x in [('one','independent1','a'),('two','independent2','b')]]
  for t in threads:t.start()
  for t in threads:t.join()
  self.assertEqual(errors,[]);self.assertEqual(self.r.retrieve_binding('one','b_independent1').value,{'key':'a'});self.assertEqual(self.r.retrieve_binding('two','b_independent2').value,{'key':'b'})

 def test_explicit_memory_retrieval_never_performs_fresh_observation(self):
  self.req('one','source','fresh');self.acquire('one','source');ref=self.r.store._bindings['b_source'].data_ref
  self.req('two','snapshot','snapshot',snapshot_data_ref=ref)
  self.assertEqual(self.resolver.bind_existing('two','snapshot',ref,'b_snapshot',AUTH),self.value)
  self.assertEqual(len(self.count),1);self.assertEqual(self.r.store._bindings['b_snapshot'].data_ref,ref)
  self.req('two','fresh_req','fresh')
  with self.assertRaisesRegex(ValueError,'world observation'):self.resolver.bind_existing('two','fresh_req',ref,'b_fresh_req',AUTH)
  self.assertEqual(len(self.count),1)

 def test_mutation_result_cannot_be_published_as_world_observation(self):
  self.registry.register(Action('write',lambda:{'ok':True},{},'dict',execution_type='external_mutation'))
  self.r.create_binding('one',{'id':'write_result','name':'write','data_type':'dict'})
  self.r.execute_action('one','write',{},'write_result',idempotency_key='write-1')
  with self.assertRaisesRegex(ValueError,'observation action'):self.resolver.publish_observed_binding('one','write_result',AUTH)
  self.assertEqual(self.r.store._bindings['write_result'].storage,'shared')
