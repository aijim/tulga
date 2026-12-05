"""Bridge TULGA v0.1's flat controller to τ²'s official tool orchestrator.

No benchmark tool executes here: the benchmark owns tool execution and returns
ToolMessage results. A session task survives continuing customer turns.
"""
import json
from dataclasses import dataclass,field
from tau2.agent.base_agent import HalfDuplexAgent
from tau2.data_model.message import AssistantMessage,UserMessage,ToolMessage,MultiToolMessage,ToolCall
from tulga import TulgaAgent


class DelegatedTauBackend:
    def __init__(self,tools):
        self.tools={tool.name:tool for tool in tools};self.queue=[]
    def list_capabilities(self):
        return [{'name':name,'description':tool.openai_schema['function'].get('description','')+' Supply arguments_json matching this schema: '+json.dumps(tool.openai_schema['function']['parameters'],ensure_ascii=False),
                 'inputs':{'arguments_json':'str'},'asynchronous':True,'execution_type':'unknown'} for name,tool in self.tools.items()]
    def validate(self,name,args):
        if name not in self.tools or not isinstance(args,dict) or set(args)!={'arguments_json'} or not isinstance(args['arguments_json'],str) or len(args['arguments_json'])>32000:raise ValueError('invalid or unauthorized tool call')
        values=json.loads(args['arguments_json'],parse_constant=lambda _:(_ for _ in ()).throw(ValueError('non-finite number')))
        if not isinstance(values,dict):raise ValueError('tool arguments must be an object')
        tool=self.tools[name]
        if set(values)-set(tool.params.model_fields):raise ValueError('unknown tool argument')
        parsed=tool.params.model_validate(values,strict=True).model_dump(exclude_unset=True)
        return {'arguments_json':json.dumps(parsed,ensure_ascii=False)}
    def execute(self,name,args,execution_id):
        args=self.validate(name,args);self.queue.append({'id':execution_id,'name':name,'arguments':json.loads(args['arguments_json'])})
        return {'status':'waiting','continuation':{}}
    def poll_pending(self,execution_id,pending):return {'status':'waiting'}


@dataclass
class State:
    agent:object
    backend:object
    history:list=field(default_factory=list)
    active_task:str|None=None
    turns:int=0

class TulgaReactiveTauAgent(HalfDuplexAgent):
    def __init__(self,tools,domain_policy,client,budget=30):
        super().__init__(tools,domain_policy);self.client=client;self.budget=budget;self.calls=[];self.errors=[]
    def get_init_state(self,message_history=None):
        backend=DelegatedTauBackend(self.tools);agent=TulgaAgent(self.client,backend,timeout_seconds=None)
        # The benchmark orchestrator returns a tool result immediately on the
        # next turn; intention bindings are internal to this delegation bridge.
        for name in backend.tools:
            action=agent._controller.runtime.registry.actions[name]
            action.description=action.description.split(' This action waits for a future reply:')[0]
        history=[m.model_dump(mode='json',exclude_none=True,exclude={'usage','cost','timestamp','raw_data'}) for m in (message_history or [])]
        return State(agent,backend,history)
    def generate_next_message(self,message,state):
        messages=message.tool_messages if isinstance(message,MultiToolMessage) else [message]
        for item in messages:
            state.history.append(item.model_dump(mode='json',exclude_none=True,exclude={'usage','cost','timestamp','raw_data'}))
            if isinstance(item,ToolMessage):
                payload={'status':'failed','error':str(item.content)} if item.error else {'status':'completed','value':item.content}
                state.agent.observe(item.id,payload)
            elif isinstance(item,UserMessage):
                if state.active_task and state.agent.inspect(state.active_task)['status']=='waiting':raise ValueError('new user turn arrived while an action is pending')
                if state.active_task and state.agent.inspect(state.active_task)['status']=='active':
                    state.agent.continue_task(state.active_task,item.content)
                else:
                    state.turns+=1;state.active_task='tau_turn_'+str(state.turns)
                    task='Respond to the customer under the domain policy. Initial public conversation: '+json.dumps(state.history,ensure_ascii=False,default=str)
                    remaining=self.budget-len(self.calls)
                    if remaining<=0:
                        out=AssistantMessage.text('I cannot continue because the execution budget is exhausted.')
                        state.history.append(out.model_dump(mode='json',exclude_none=True));return out,state
                    state.agent.submit(task,execution_mode='reactive',task_id=state.active_task,budget=remaining,constraints=[self.domain_policy],conversational=True)
        task=state.active_task
        if not task:raise ValueError('missing initial user message')
        prior=state.agent.inspect(task).get('model_calls',0)
        for _ in range(3):
            state.agent.advance(max_steps=1)
            if state.backend.queue or state.agent.inspect(task)['status']!='active' or state.agent._controller.runtime.agent_state['__flat_reactive__'][task].get('awaiting_user'):break
        flat=state.agent._controller.runtime.agent_state['__flat_reactive__'][task]
        for trace in flat['traces'][prior:]:self.calls.append(trace)
        if state.backend.queue:
            request=state.backend.queue.pop(0)
            out=AssistantMessage.text('',tool_calls=[ToolCall(id=request['id'],name=request['name'],arguments=request['arguments'],requestor='assistant')])
        elif flat.get('awaiting_user'):
            out=AssistantMessage.text(flat['last_response'])
        else:
            self.errors.extend([t.get('error') for t in flat['traces'][prior:] if t.get('error')])
            if state.agent.inspect(task)['status']=='active':
                state.agent._controller.runtime.block_task(task,'adapter recovery limit reached')
            out=AssistantMessage.text('I cannot proceed with the available information.')
        state.history.append(out.model_dump(mode='json',exclude_none=True,exclude={'usage','cost','timestamp','raw_data'}));return out,state
