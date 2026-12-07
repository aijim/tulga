import json
from tempfile import TemporaryDirectory

from agent.model_client import ModelResponse
from tulga import TulgaAgent


class Backend:
    def __init__(self):self.calls=[]
    def list_capabilities(self):return [{'name':'echo','description':'Echo input','inputs':{'value':'str'}}]
    def validate(self,name,args):
        if name!='echo' or set(args)!={'value'} or not isinstance(args['value'],str):raise ValueError('invalid')
        return args
    def execute(self,name,args,execution_id):self.calls.append(args['value']);return {'status':'completed','value':{'echo':args['value']}}


class Model:
    def __init__(self,plan,inputs):self.plan=plan;self.inputs=inputs;self.calls=0
    def complete(self,prompt):
        self.calls+=1
        return ModelResponse(json.dumps({'kind':'tool','name':'execute_plan','arguments':{'plan':self.plan,'inputs':self.inputs}}))


def body():
    return {'control':'sequence','steps':[{'id':'send','action':'echo','arguments':{'value':{'$input':'item'}}}],
            'outputs':{'value':{'$step':'send'}}}


def test_model_selects_bounded_foreach_over_exposed_action():
    plan={'control':'foreach','collection':{'$input':'items'},'body':body()}
    backend=Backend();model=Model(plan,{'items':'$source'})
    with TemporaryDirectory() as directory:
        agent=TulgaAgent(model,backend,artifact_root=directory,enable_collection_primitives=True)
        agent.submit('echo items',task_id='task',inputs={'source':['a','b','c']},budget=1,compact_references=True)
        agent.advance()
        assert backend.calls==['a','b','c'] and model.calls==1
        result=agent._controller.runtime.retrieve_binding('task','task:action_1').value
        assert result['actions_executed']==3 and len(result['result'])==3


def test_foreach_limit_rejects_before_any_effect():
    plan={'control':'foreach','collection':{'$input':'items'},'body':body()}
    backend=Backend();model=Model(plan,{'items':'$source'})
    with TemporaryDirectory() as directory:
        agent=TulgaAgent(model,backend,artifact_root=directory,enable_collection_primitives=True)
        agent.submit('echo',task_id='task',inputs={'source':['x']*51},budget=1,compact_references=True)
        agent.advance()
        assert backend.calls==[]
        assert 'iteration limit' in agent.evidence('task')['model_traces'][0]['error']


def test_subtask_uses_explicit_host_runner():
    plan={'control':'subtask','goal':'interpret','outputs':['answer']}
    seen=[]
    def goal_runner(frame,goal,inputs):seen.append((goal,inputs));return {'answer':inputs['item'].upper()}
    with TemporaryDirectory() as directory:
        agent=TulgaAgent(Model(plan,{'item':'hello'}),Backend(),artifact_root=directory,
                         enable_collection_primitives=True,control_goal_runner=goal_runner)
        agent.submit('subtask',task_id='task',budget=1);agent.advance()
        assert seen==[('interpret',{'item':'hello'})]
        assert agent._controller.runtime.retrieve_binding('task','task:action_1').value['result']=={'answer':'HELLO'}


def test_plan_cannot_use_action_hidden_from_model():
    from runtime.unified.reactive_mapping import map_input
    from runtime.unified.neural_mapping import MappingContext
    def hide(request,invocation_id):
        prompt,tools,context=map_input(request,invocation_id)
        prompt['available_actions']=[a for a in prompt['available_actions'] if a['name']!='echo']
        capabilities=tuple(c for c in context.capabilities if json.loads(c)['name']!='echo')
        return prompt,tools,MappingContext(invocation_id,context.references,capabilities,context.output_contract)
    backend=Backend();model=Model({'control':'foreach','collection':['secret'],'body':body()}, {})
    with TemporaryDirectory() as directory:
        agent=TulgaAgent(model,backend,artifact_root=directory,enable_collection_primitives=True,reactive_input_mapper=hide)
        agent.submit('try hidden',task_id='task',budget=1);agent.advance()
        assert backend.calls==[]
        assert 'registered synchronous action' in agent.evidence('task')['model_traces'][0]['error']
