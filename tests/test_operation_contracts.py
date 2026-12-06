"""Offline regression coverage for task-independent operation contracts."""
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from tulga.adapters.workplace.table_processing import TableProcessingBackend
from tulga.runtime.data_processing.table import transform
from tulga.runtime.unified.core import TaskRuntime
from tulga.runtime.unified.information import InformationResolver
from tests.test_flat_reactive import Echo
from tests.test_hybrid_agent import FakeClient
from tulga import TulgaAgent


class CSVContractTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.runtime = TaskRuntime(); self.runtime.enable_artifacts(self.tmp.name)
        self.runtime.create_task('parse', task_id='root')
        self.backend = TableProcessingBackend(self.runtime); self.backend.activate_frame('root')

    def parse(self, content, schema):
        name = 'b'+str(len(self.runtime.store._bindings))
        self.runtime.create_binding('root', {'id':name,'name':name,'data_type':'str'})
        self.runtime.resolve_binding('root',name,content,{'source':'fixture'})
        result=self.backend.execute('parse_csv_table',{'binding':name,'schema_json':schema},'parse')
        return InformationResolver(self.runtime).get_data(result['value']['data_ref'],self.backend._authorization())

    def test_raw_and_normalized_schema_keys_and_source_preservation(self):
        source='Name, Date, Clock-in, Clock-out\nExample, 2026-01-01, 09:00, 18:00\n'
        raw={'Name':'string',' Date':'string',' Clock-in':'string',' Clock-out':'string'}
        clean={k.strip():v for k,v in raw.items()}
        self.assertEqual(self.parse(source,json.dumps(raw)),self.parse(source,json.dumps(clean)))
        self.assertEqual(source,'Name, Date, Clock-in, Clock-out\nExample, 2026-01-01, 09:00, 18:00\n')

    def test_collision_and_missing_column_feedback(self):
        with self.assertRaisesRegex(ValueError,'headers collide'):
            self.parse('A, A\nx,y\n','{"A":"string"}')
        with self.assertRaisesRegex(ValueError,'schema keys collide'):
            self.parse('A\nx\n','{"A":"string"," A ":"string"}')
        with self.assertRaisesRegex(ValueError,'duplicate key'):
            self.parse('A\nx\n','{"A":"string","A":"integer"}')
        with self.assertRaisesRegex(ValueError,"missing schema keys:.*B.*unexpected schema keys:.*C.*available headers"):
            self.parse('A,B\nx,y\n','{"A":"string","C":"string"}')
        with self.assertRaisesRegex(ValueError,'must be string, integer or decimal'):
            self.parse('A\nx\n','{"A":"float"}')


class ArithmeticContractTests(unittest.TestCase):
    def setUp(self):
        self.table={'schema':{'minutes':'integer','days':'integer'},'rows':[{'minutes':510,'days':2}]}
    def spec(self,rule):return {'operation':'derive','missing':'reject','derived':[rule]}
    def test_divisor_conversion_and_legacy_compatibility(self):
        base={'function':'divide','numerator':'minutes','denominator':'days','places':12,'as':'hours'}
        new,_=transform(self.table,self.spec({**base,'unit_divisor':60}))
        old,_=transform(self.table,self.spec({**base,'scale':60}))
        self.assertEqual(new,old);self.assertEqual(Decimal(new['rows'][0]['hours']),Decimal('4.25'))
        direct,_=transform(self.table,self.spec(base));self.assertEqual(Decimal(direct['rows'][0]['hours']),Decimal('255'))
    def test_recorded_invalid_scale_is_actionable_and_no_eval(self):
        rule={'function':'divide','numerator':'minutes','denominator':'days','scale':0.016666666666666666,'places':12,'as':'hours'}
        with self.assertRaisesRegex(ValueError,r'unit_divisor.*integer.*numerator / \(denominator \* unit_divisor\)'):
            transform(self.table,self.spec(rule))
        with self.assertRaisesRegex(ValueError,'cannot be combined'):
            transform(self.table,self.spec({**rule,'unit_divisor':60}))
        with self.assertRaisesRegex(ValueError,'integer 0..12'):
            transform(self.table,self.spec({**rule,'scale':60,'places':13}))
        with self.assertRaises(ValueError):
            transform(self.table,self.spec({**rule,'scale':'__import__("os")'}))
    def test_grouping_error_identifies_available_columns(self):
        with self.assertRaisesRegex(ValueError,'available columns:.*minutes.*days'):
            transform(self.table,{'operation':'group_aggregate','missing':'reject','group_by':['unknown'],'aggregates':[{'column':'days','function':'sum','as':'total'}]})
        with self.assertRaisesRegex(ValueError,'expected sum, count, min, or max'):
            transform(self.table,{'operation':'group_aggregate','missing':'reject','group_by':[],'aggregates':[{'column':'days','function':'mean','as':'total'}]})


class ReactiveRepeatTests(unittest.TestCase):
    def test_repeated_invalid_decisions_stop_without_repeat_execution(self):
        class Failed(Echo):
            def execute(self,name,args,eid):self.calls.append(args);raise ValueError('invalid input: expected nonempty')
        bad={'kind':'tool','name':'echo','arguments':{'value':'x'}}; backend=Failed()
        agent=TulgaAgent(FakeClient([bad]*8),backend);task=agent.submit('work',budget=8);agent.advance()
        self.assertEqual(agent.inspect(task)['status'],'blocked');self.assertEqual(agent.inspect(task)['model_calls'],3);self.assertEqual(len(backend.calls),1)
    def test_corrected_decision_can_succeed(self):
        class FailedOnce(Echo):
            def execute(self,name,args,eid):
                if args['value']=='bad':self.calls.append(args);raise ValueError('expected good')
                return super().execute(name,args,eid)
        bad={'kind':'tool','name':'echo','arguments':{'value':'bad'}};good={'kind':'tool','name':'echo','arguments':{'value':'good'}}
        backend=FailedOnce();agent=TulgaAgent(FakeClient([bad,bad,good,{'kind':'respond','text':'done'}]),backend)
        task=agent.submit('work',budget=5);agent.advance();self.assertEqual(agent.inspect(task)['status'],'completed');self.assertEqual(len(backend.calls),2)
    def test_repeat_limit_survives_snapshot_and_protects_uncertain_effects(self):
        class Uncertain(Echo):
            def list_capabilities(self):return [{'name':'echo','description':'mutate','inputs':{'value':'str'},'execution_type':'external_mutation'}]
            def execute(self,name,args,eid):self.calls.append(args);raise RuntimeError('uncertain effect')
        bad={'kind':'tool','name':'echo','arguments':{'value':'x'}};backend=Uncertain()
        agent=TulgaAgent(FakeClient([bad,bad]),backend);task=agent.submit('work',task_id='task',budget=6)
        agent.advance(max_steps=2);self.assertEqual(agent.inspect(task)['status'],'active');self.assertEqual(len(backend.calls),1)
        history=agent._controller.runtime.agent_state['__flat_reactive__'][task]['history']
        self.assertIn('reconcile any possible effects',history[-1]['error'])
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'snapshot';agent.save(path);restored_backend=Uncertain()
            agent=TulgaAgent.resume(path,FakeClient([bad]),restored_backend);agent.advance()
            self.assertEqual(agent.inspect(task)['status'],'blocked');self.assertEqual(agent.inspect(task)['model_calls'],3)
            self.assertEqual(restored_backend.calls,[])

if __name__=='__main__': unittest.main()
