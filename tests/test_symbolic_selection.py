import json
import unittest
from unittest.mock import patch
from pathlib import Path
try:
    from diagnostics.symbolic.dataset import clean, observations
    from diagnostics.symbolic.serializers import serialize_binding, structural_paths, retrieve_observation
    from diagnostics.symbolic.reference_experiment import check_policy, evaluate, prompt_for, equivalent_recorded_arguments
    from diagnostics.symbolic.computation_experiment import get_case, expression, render_number, run as run_count
    from diagnostics.symbolic.refund_experiment import get_case as get_refund_case, run as run_refund
    from tau2.data_model.message import AssistantMessage
    from runtime.execution_binding.store import ExecutionBindings
    AVAILABLE=True
except ImportError:
    AVAILABLE=False

@unittest.skipUnless(AVAILABLE,'install pinned tau2')
class SymbolicSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases=[json.loads(s) for s in Path('datasets/symbolic_selection/reference_cases.jsonl').read_text().splitlines()]
    def test_prefix_and_sources_do_not_use_future(self):
        self.assertEqual(len(self.cases),10)
        for case in self.cases:
            messages=json.loads(Path(case['source']).read_text())['simulation']['messages']
            self.assertEqual(case['observed_prefix'],[clean(m) for m in messages[:case['decision_message_index']]])
            self.assertEqual(case['bindings'],observations(case['observed_prefix']))
            for b in case['bindings']:
                self.assertLess(b['provenance']['message_index'],case['decision_message_index'])
                self.assertEqual(retrieve_observation(case,b['id'])['id'],b['provenance']['tool_call_id'])
    def test_serializer_projection_and_raw_provenance(self):
        b={'id':'b','name':'example','data_type':'json','value':{'item_id':'secret_id','name':'book','price':2},'meaning':'description','intention':'purpose','producer':'tool','provenance':{'message_index':3,'raw_observation':'SECRET_RAW'}}
        # The serializer must never automatically duplicate raw observation payloads.
        for variant in ('complete','directory','projection','provenance'):
            output=serialize_binding(b,variant,'S4',structural_paths(b))
            self.assertNotIn('SECRET_RAW',json.dumps(output))
        nested=dict(b,provenance=[{'event':'tool_result','details':{'raw_observation':'SECRET_RAW'}}])
        self.assertNotIn('SECRET_RAW',json.dumps(serialize_binding(nested,'provenance','S4')))
        projection=serialize_binding(b,'projection','S1',structural_paths(b))
        self.assertTrue(any(x['value']=='book' for x in projection['selected_values']))
        self.assertFalse(any(x['value']=='secret_id' for x in projection['selected_values']))
    def test_recorded_arguments_are_not_put_into_prompt(self):
        case=dict(self.cases[0],recorded_arguments={'sentinel':'NOT_IN_PROMPT_SENTINEL'})
        for policy in ('R1','R2','R3','R4','R5'):
            messages,_=prompt_for(case,policy,'S1')
            self.assertNotIn('NOT_IN_PROMPT_SENTINEL',json.dumps([m.model_dump(mode='json') for m in messages]))
    def test_required_policy_blocks_tool_origin_literal_and_accepts_reference(self):
        case=self.cases[1]
        from diagnostics.symbolic.reference_experiment import acquired
        values=[]
        from diagnostics.symbolic.serializers import fields
        for b in case['bindings']:
            values.extend(v for _,v in fields(b['value']) if isinstance(v,str) and acquired(v,case))
        self.assertTrue(values)
        literal={'product_id':values[0]}
        self.assertTrue(check_policy(literal,'R4',case))
        self.assertFalse(check_policy({'product_id':{'$ref':{'binding':'x','path':[]}}},'R4',case))
        user_first={'observed_prefix':[{'role':'user','content':'Use identifier abc'}, {'role':'tool','content':'abc'}],
                    'bindings':[{'id':'b','value':'abc'}]}
        self.assertFalse(check_policy({'product_id':'abc'},'R4',user_first))
    def test_expression_executes_from_real_observation(self):
        case=get_case();self.assertEqual(case['expected_count'],10)
        store=ExecutionBindings();store.create({'id':'product','name':'product'});store.resolve('product',case['product'],{'source':'test'})
        expr={'op':'count','input':{'op':'filter','input':{'$ref':{'binding':'product','path':['variants']}},'parameters':{'path':['available'],'equals':True}}}
        trace=[];self.assertEqual(expression(store,expr,trace),10);self.assertEqual(len(trace),2)
        self.assertTrue(render_number('There are 10 options.',10));self.assertFalse(render_number('There are 12 options.',10))
    def test_return_order_is_multiset_but_exchange_order_is_not(self):
        a={'order_id':'x','item_ids':['a','b','a'],'payment_method_id':'p'}
        b={'order_id':'x','item_ids':['a','a','b'],'payment_method_id':'p'}
        self.assertTrue(equivalent_recorded_arguments('return_delivered_order_items',a,b))
        self.assertFalse(equivalent_recorded_arguments('exchange_delivered_order_items',a,b))
        self.assertFalse(equivalent_recorded_arguments('return_delivered_order_items',a,dict(b,item_ids=['a','b','b'])))
    def test_expression_compares_computed_values(self):
        store=ExecutionBindings()
        store.create({'id':'source','name':'numbers'})
        store.resolve('source',{'old':[5,3],'new':[4,2]},{'source':'test'})
        expr={'op':'compare','input':{'op':'sum','input':{'$ref':{'binding':'source','path':['new']}}},
              'parameters':{'operator':'lt','value':{'op':'sum','input':{'$ref':{'binding':'source','path':['old']}}}}}
        trace=[]
        self.assertIs(expression(store,expr,trace),True)
        self.assertEqual([x['operation'] for x in trace],['sum','sum','compare'])
    def test_refund_case_uses_only_earlier_observations(self):
        case=get_refund_case()
        raw=json.loads(Path(case['source']).read_text())['simulation']['messages']
        self.assertEqual(case['question'],raw[case['question_index']]['content'])
        self.assertTrue(all(i < case['question_index'] for i in case['tool_message_indices']))
        self.assertEqual(case['expected_outcome'],'refund')
        self.assertEqual(case['expected_difference'],'-16.63')
    def test_computation_expected_labels_are_not_sent_to_model(self):
        count=dict(get_case(),expected_count='HIDDEN_EXPECTED_COUNT')
        refund=dict(get_refund_case(),expected_difference='HIDDEN_EXPECTED_REFUND')
        with patch('diagnostics.symbolic.computation_experiment.generate',return_value=AssistantMessage.text('{"kind":"respond","text":"unknown"}')):
            out=run_count(count,'O1',0,'model')
        with patch('diagnostics.symbolic.refund_experiment.generate',return_value=AssistantMessage.text('{"kind":"respond","text":"unknown"}')):
            other=run_refund(refund,'O1',0,'model')
        self.assertNotIn('HIDDEN_EXPECTED_COUNT',json.dumps(out['calls'][0]['prompt']))
        self.assertNotIn('HIDDEN_EXPECTED_REFUND',json.dumps(other['calls'][0]['prompt']))
if __name__=='__main__':unittest.main()
