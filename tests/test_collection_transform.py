import pytest
import json
from tempfile import TemporaryDirectory

from runtime.data_processing.collections import transform_collection


def test_union_intersection_unique_and_count_preserve_order_and_types():
    assert transform_collection([1,2,2],[[2,3]], [{'op':'union','other':0},{'op':'count'}])==3
    assert transform_collection([3,1,2,1],[[2,1]], [{'op':'intersection','other':0}])==[1,2]
    assert transform_collection([1,'1',True,1],[],[{'op':'unique'}])==[1,'1',True]


def test_nested_pluck_filter_top_k_and_projection():
    rows=[{'song':{'id':1},'genre':'r&b','plays':7,'title':'a'},
          {'song':{'id':2},'genre':'rock','plays':100,'title':'b'},
          {'song':{'id':3},'genre':'r&b','plays':10,'title':'c'},
          {'song':{'id':3},'genre':'r&b','plays':10,'title':'duplicate'}]
    pipeline=[{'op':'filter','path':['genre'],'comparison':'eq','value':'r&b'},
              {'op':'unique','path':['song','id']},
              {'op':'sort','path':['plays'],'order':'descending'},
              {'op':'take','count':2},{'op':'select','fields':['title']}]
    assert transform_collection(rows,[],pipeline)==[{'title':'c'},{'title':'a'}]
    assert transform_collection([{'ids':[1,2]},{'ids':[2,3]}],[],[{'op':'pluck','path':['ids'],'flatten':True},{'op':'unique'}])==[1,2,3]


def test_rejects_ambiguous_or_unbounded_input():
    for rows,ops in [([{'x':1},{}],[{'op':'sort','path':['x'],'order':'descending'}]),
                     ([{'x':1},{'x':'2'}],[{'op':'sort','path':['x'],'order':'ascending'}]),
                     ([1],[{'op':'count'},{'op':'count'}]),
                     ([float('nan')],[{'op':'unique'}])]:
        with pytest.raises((ValueError,TypeError)):transform_collection(rows,[],ops)


def test_model_selects_transform_using_scoped_compact_reference():
    from agent.model_client import ModelResponse
    from tulga import TulgaAgent
    class Backend:
        def list_capabilities(self):return []
    class Model:
        def __init__(self):self.prompts=[]
        def complete(self,prompt):
            self.prompts.append(json.loads(prompt))
            if len(self.prompts)==1:
                return ModelResponse(json.dumps({'kind':'tool','name':'transform_collection','arguments':{
                    'data':'$source','others':[],
                    'operations':[{'op':'unique'},{'op':'sort','path':[],'order':'descending'},{'op':'take','count':2}]}}))
            return ModelResponse(json.dumps({'kind':'respond','text':'done'}))
    with TemporaryDirectory() as directory:
        model=Model();agent=TulgaAgent(model,Backend(),artifact_root=directory,enable_collection_primitives=True)
        task=agent.submit('find top two',task_id='task',inputs={'source':[1,4,2,4,3]},compact_references=True,budget=2)
        agent.advance();assert agent.inspect(task)['status']=='completed'
        assert any(a['name']=='transform_collection' for a in model.prompts[0]['available_actions'])
        history=agent._controller.runtime.agent_state['__flat_reactive__'][task]['history']
        assert history[0]['result']['value']==[4,3]


def test_collection_primitive_restores_from_snapshot():
    from pathlib import Path
    from agent.model_client import ModelResponse
    from tulga import TulgaAgent
    class Backend:
        def list_capabilities(self):return []
    class Model:
        def complete(self,prompt):return ModelResponse(json.dumps({'kind':'tool','name':'transform_collection','arguments':{'data':'$source','others':[],'operations':[{'op':'count'}]}}))
    with TemporaryDirectory() as directory:
        agent=TulgaAgent(Model(),Backend(),artifact_root=directory,enable_collection_primitives=True)
        agent.submit('count',task_id='task',inputs={'source':[1,2,3]},compact_references=True,budget=1)
        path=Path(directory)/'snapshot.json';agent.save(path)
        restored=TulgaAgent.resume(path,Model(),Backend());restored.advance()
        assert restored._controller.runtime.retrieve_binding('task','task:action_1').value==3
