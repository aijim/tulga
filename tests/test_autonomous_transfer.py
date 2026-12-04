import tempfile,unittest,json
from pathlib import Path
from experiments.autonomous_transfer import DATA,Inspector,LocalTransfer,ViewClient
from adapters.workplace.browser_backend import CombinedBackend
from tests.test_hybrid_agent import FakeClient
from tulga import TulgaAgent
class TransferAdapterTests(unittest.TestCase):
 def test_model_interface_writes_exact_source_via_visible_binding(self):
  with tempfile.TemporaryDirectory() as tmp:
   backend=LocalTransfer(Path(tmp)/'result.json');model=FakeClient([{'kind':'tool','name':'read_records','arguments':{}},{'kind':'tool','name':'write_records_from_binding','arguments':{'binding':'task:action_1'}},{'kind':'respond','text':'done'}]);wrapper=ViewClient(model,'reference_contract');agent=TulgaAgent(wrapper,CombinedBackend(backend,Inspector()),artifact_root=Path(tmp)/'artifacts',artifact_threshold=1);wrapper.agent=agent
   agent.submit('Copy records',execution_mode='reactive',task_id='task',budget=3);agent.advance()
   self.assertEqual(json.loads(backend.path.read_text()),DATA);self.assertEqual(agent.inspect('task')['status'],'completed');self.assertNotIn('cust-0000',json.dumps(wrapper.prompts[1]['history']))
