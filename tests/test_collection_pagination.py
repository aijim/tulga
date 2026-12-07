import json
from tempfile import TemporaryDirectory

from agent.model_client import ModelResponse
from tulga import TulgaAgent


class Pages:
    def __init__(self, fail_at=None):self.calls=[];self.fail_at=fail_at
    def list_capabilities(self):return [{'name':'read_page','description':'read pages','inputs':{'arguments_json':'str'}}]
    def pagination_contracts(self):
        return {'read_page':{'index_key':'page','size_key':'size','page_size':2,'start_index':0,
                             'result_path':['value','parsed_output'],'wrapped_json':True}}
    def validate(self,name,args):
        if name!='read_page' or set(args)!={'arguments_json'}:raise ValueError('invalid')
        return args
    def execute(self,name,args,execution_id):
        params=json.loads(args['arguments_json']);self.calls.append(params['page'])
        if params['page']==self.fail_at:raise RuntimeError('temporary error')
        return {'status':'completed','value':{'parsed_output':[[1,2],[3]][params['page']]}}


class Model:
    def __init__(self,max_pages):self.max_pages=max_pages
    def complete(self,prompt):
        return ModelResponse(json.dumps({'kind':'tool','name':'collect_pages','arguments':{
            'action':'read_page','arguments':{'token':'$source'},'max_pages':self.max_pages}}))


def run(backend,max_pages):
    with TemporaryDirectory() as directory:
        agent=TulgaAgent(Model(max_pages),backend,artifact_root=directory,enable_collection_primitives=True)
        agent.submit('collect',task_id='task',inputs={'source':'token'},budget=1,compact_references=True)
        agent.advance()
        return agent._controller.runtime.retrieve_binding('task','task:action_1').value


def test_collect_pages_proves_completion_on_short_page():
    backend=Pages();result=run(backend,3)
    assert result['items']==[1,2,3] and result['complete'] is True
    assert result['pages_completed']==2 and backend.calls==[0,1]


def test_collect_pages_labels_limit_and_failure_as_partial():
    result=run(Pages(),1)
    assert result['items']==[1,2] and result['complete'] is False and result['stop_reason']=='page_limit'
    result=run(Pages(fail_at=1),3)
    assert result['items']==[1,2] and result['complete'] is False and result['stop_reason']=='page_error'
    assert result['pages_completed']==1 and result['error_type']=='RuntimeError'


def test_incomplete_page_items_cannot_be_processed_as_complete():
    class TwoStepModel:
        def __init__(self):self.calls=0
        def complete(self,prompt):
            self.calls+=1
            if self.calls==1:
                return ModelResponse(json.dumps({'kind':'tool','name':'collect_pages','arguments':{
                    'action':'read_page','arguments':{},'max_pages':1}}))
            return ModelResponse(json.dumps({'kind':'tool','name':'transform_collection','arguments':{
                'data':'$task:action_1.items','others':[],'operations':[{'op':'count'}]}}))
    with TemporaryDirectory() as directory:
        agent=TulgaAgent(TwoStepModel(),Pages(),artifact_root=directory,enable_collection_primitives=True)
        agent.submit('count',task_id='task',budget=2,compact_references=True)
        agent.advance()
        history=agent._controller.runtime.agent_state['__flat_reactive__']['task']['history']
        assert 'collection is incomplete' in history[-1]['error']
