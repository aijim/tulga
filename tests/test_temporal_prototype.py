import asyncio
import importlib.util
import multiprocessing
import unittest
import uuid

HAS_TEMPORAL=importlib.util.find_spec('temporalio') is not None

def temporal_worker_process(target,queue,ready):
 async def run():
  from temporalio.client import Client
  from temporalio.worker import Worker
  from experiments.temporal_prototype.activities import start_collection,deliver_event
  from experiments.temporal_prototype.workflows import ReplyWait,TULGACollection
  client=await Client.connect(target)
  async with Worker(client,task_queue=queue,workflows=[ReplyWait,TULGACollection],activities=[start_collection,deliver_event],max_cached_workflows=0):
   ready.set();await asyncio.Event().wait()
 asyncio.run(run())

@unittest.skipUnless(HAS_TEMPORAL,'optional Temporal SDK is not installed')
class TemporalPrototypeTests(unittest.IsolatedAsyncioTestCase):
 async def asyncSetUp(self):
  from temporalio.testing import WorkflowEnvironment
  try:self.env=await asyncio.wait_for(WorkflowEnvironment.start_time_skipping(),30)
  except Exception as exc:self.skipTest('Temporal test server unavailable: '+type(exc).__name__)
 async def asyncTearDown(self):await self.env.shutdown()
 def worker(self,queue):
  from datetime import timedelta
  from temporalio.worker import Worker
  from experiments.temporal_prototype.activities import start_collection,deliver_event
  from experiments.temporal_prototype.workflows import ReplyWait,TULGACollection
  return Worker(self.env.client,task_queue=queue,workflows=[ReplyWait,TULGACollection],activities=[start_collection,deliver_event],max_cached_workflows=0,sticky_queue_schedule_to_start_timeout=timedelta(seconds=1))
 async def pending(self,handle,count):
  from experiments.temporal_prototype.workflows import TULGACollection
  for _ in range(100):
   try:
    state=await handle.query(TULGACollection.status)
    if len(state['pending'])==count and state['stage']=='waiting':return state['pending']
   except Exception:pass
   await asyncio.sleep(0.1)
  self.fail('workflow did not reach the expected waiting state')
 async def test_worker_restart_signal_delivery_and_reverse_order(self):
  from experiments.temporal_prototype.workflows import TULGACollection
  queue='test-'+uuid.uuid4().hex;wid='workflow-'+uuid.uuid4().hex
  async with self.worker(queue):
   handle=await self.env.client.start_workflow(TULGACollection.run,{'recipients':['A','B'],'timeout_seconds':3600},id=wid,task_queue=queue)
   pending=await self.pending(handle,2)
  event_b={'id':'reply-b','correlation_id':pending[1],'text':'B'}
  await handle.signal(TULGACollection.deliver,event_b);await handle.signal(TULGACollection.deliver,event_b)
  await handle.signal(TULGACollection.deliver,{'id':'reply-b','correlation_id':pending[1],'text':'conflicting'})
  await handle.signal(TULGACollection.deliver,{'id':'unknown','correlation_id':'unknown','text':'unmatched'})
  async with self.worker(queue):
   await handle.signal(TULGACollection.deliver,{'id':'reply-a','correlation_id':pending[0],'text':'A'})
   result=await asyncio.wait_for(handle.result(),20)
  self.assertEqual(result['result'],[{'name':'A','value':'A'},{'name':'B','value':'B'}])
  self.assertEqual(result['snapshot']['frames']['temporal_demo']['status'],'completed')
  self.assertEqual(len(result['snapshot']['receipts']),2)
  self.assertEqual(result['conflicts'],['reply-b']);self.assertEqual(result['unmatched'],['unknown'])
 async def test_separate_worker_processes_restore_queued_signals(self):
  from experiments.temporal_prototype.workflows import TULGACollection
  context=multiprocessing.get_context('spawn');queue='test-'+uuid.uuid4().hex
  target=self.env.client.service_client.config.target_host;first_ready=context.Event();second_ready=context.Event()
  first=context.Process(target=temporal_worker_process,args=(target,queue,first_ready));second=None
  try:
   first.start();self.assertTrue(await asyncio.to_thread(first_ready.wait,15))
   handle=await self.env.client.start_workflow(TULGACollection.run,{'recipients':['A','B'],'timeout_seconds':3600},id='workflow-'+uuid.uuid4().hex,task_queue=queue)
   pending=await self.pending(handle,2)
   first.terminate();await asyncio.to_thread(first.join,10);self.assertFalse(first.is_alive())
   await handle.signal(TULGACollection.deliver,{'id':'reply-b','correlation_id':pending[1],'text':'B'})
   second=context.Process(target=temporal_worker_process,args=(target,queue,second_ready));second.start();self.assertTrue(await asyncio.to_thread(second_ready.wait,15))
   await handle.signal(TULGACollection.deliver,{'id':'reply-a','correlation_id':pending[0],'text':'A'})
   result=await asyncio.wait_for(handle.result(),30)
   self.assertEqual(result['result'],[{'name':'A','value':'A'},{'name':'B','value':'B'}]);self.assertEqual(len(result['snapshot']['receipts']),2)
  finally:
   for process in (first,second):
    if process is not None and process.is_alive():process.terminate();await asyncio.to_thread(process.join,10)
 async def test_durable_timer_completes_partial_collection(self):
  from experiments.temporal_prototype.workflows import TULGACollection
  queue='test-'+uuid.uuid4().hex
  async with self.worker(queue):
   handle=await self.env.client.start_workflow(TULGACollection.run,{'recipients':['A'],'timeout_seconds':2},id='workflow-'+uuid.uuid4().hex,task_queue=queue)
   result=await asyncio.wait_for(handle.result(),30)
  self.assertEqual(result['result'],[{'name':'A','value':None}])
 async def test_start_activity_failure_is_not_blindly_retried(self):
  from temporalio import activity
  from temporalio.client import WorkflowFailureError
  from temporalio.worker import Worker
  from experiments.temporal_prototype.activities import deliver_event
  from experiments.temporal_prototype.workflows import ReplyWait,TULGACollection
  attempts=[]
  @activity.defn(name='tulga.prototype.start')
  async def failing_start(request):
   attempts.append(1);raise RuntimeError('simulated uncertain external failure')
  queue='test-'+uuid.uuid4().hex
  async with Worker(self.env.client,task_queue=queue,workflows=[ReplyWait,TULGACollection],activities=[failing_start,deliver_event],max_cached_workflows=0):
   handle=await self.env.client.start_workflow(TULGACollection.run,{'recipients':['A'],'timeout_seconds':60},id='workflow-'+uuid.uuid4().hex,task_queue=queue)
   with self.assertRaises(WorkflowFailureError):await asyncio.wait_for(handle.result(),20)
  self.assertEqual(len(attempts),1)
