"""Incremental τ² adapter using the unified runtime and SkillExecutor continuations."""
import json
from dataclasses import dataclass,field
from tau2.agent.base_agent import HalfDuplexAgent
from tau2.data_model.message import AssistantMessage,UserMessage,ToolMessage,MultiToolMessage,ToolCall
from tulga.runtime.unified import TaskRuntime,Action,ActionRegistry
from tulga.runtime.unified.skills import SkillExecutor,SkillPlanner,SKILLS

@dataclass
class State:
    runtime:object
    history:list=field(default_factory=list)

class SkillTauAgent(HalfDuplexAgent):
    def __init__(self,tools,domain_policy,client):
        super().__init__(tools,domain_policy);self.client=client;self.planner=SkillPlanner(client);self.calls=[];self.errors=[]
    def get_init_state(self,message_history=None):
        registry=ActionRegistry()
        def delegated_only(**kwargs):raise RuntimeError('native action must be executed by orchestrator')
        for tool in self.tools:
            props=tool.openai_schema['function']['parameters'].get('properties',{})
            types={'string':'str','integer':'int','number':'number','boolean':'bool','array':'list','object':'dict'}
            inputs={k:types.get(v.get('type'),'json') for k,v in props.items()}
            registry.register(Action(tool.name,delegated_only,inputs,'json',kind='external',description=tool.openai_schema['function'].get('description','')))
        r=TaskRuntime(registry);r.create_task('Assist the user under the retail policy',constraints=[self.domain_policy],task_id='tau');return State(r,list(message_history or []))
    def generate_next_message(self,message,state):
        executor=SkillExecutor(state.runtime,self.planner)
        messages=message.tool_messages if isinstance(message,MultiToolMessage) else [message]
        for m in messages:
            state.history.append(m.model_dump(mode='json',exclude_none=True,exclude={'usage','cost','timestamp','raw_data'}))
            if isinstance(m,ToolMessage):executor.receive_delegated(m.id,m.content,bool(m.error))
            elif isinstance(m,UserMessage):state.runtime.receive_observation({'id':'user_'+str(len(state.history)),'role':'user','content':m.content})
        context=state.runtime.build_context('tau','next action')
        data={'instruction':'Follow policy. Choose next native tool or respond to user. Return JSON {"kind":"tool","name":"...","arguments":{...}} or {"kind":"respond","text":"..."}. Tool outputs are captured automatically; ask user if needed. Do not invent observations.',
              'policy':self.domain_policy,'native_actions':[t.openai_schema for t in self.tools], 'generic_skills_available':[],
              'runtime_context':context,'visible_history':state.history}
        prompt=json.dumps(data,ensure_ascii=False,default=str)
        call_count=len(self.calls)
        try:
            reply=self.client.complete(prompt);self.calls.append({'kind':'decision','usage':{'prompt_tokens':reply.input_tokens,'completion_tokens':reply.output_tokens},'reasoning_tokens':((reply.raw or {}).get('usage',{}).get('output_tokens_details') or {}).get('reasoning_tokens'),'latency':reply.latency_seconds,'prompt':data,'output':reply.text,'cost':None})
            text=reply.text.strip()
            if text.startswith('```'):text=text.split('\n',1)[1].rsplit('```',1)[0]
            decision=json.loads(text)
            if decision.get('kind')=='respond' and isinstance(decision.get('text'),str):
                out=AssistantMessage.text(decision['text']);state.history.append(out.model_dump(mode='json',exclude_none=True));return out,state
            if decision.get('kind')=='tool':
                tool=next(t for t in self.tools if t.name==decision['name'])
                def validate(args):
                    if not isinstance(args,dict) or set(args)-set(tool.params.model_fields):raise ValueError('invalid arguments')
                    return tool.params.model_validate(args,strict=True).model_dump(exclude_unset=True)
                request=executor.delegate('tau',tool.name,decision['arguments'],validate)
                out=AssistantMessage.text('',tool_calls=[ToolCall(id=request['id'],name=request['name'],arguments=request['arguments'],requestor='assistant')]);state.history.append(out.model_dump(mode='json',exclude_none=True));return out,state
            raise ValueError('invalid decision')
        except Exception as exc:
            self.errors.append(f'{type(exc).__name__}: {exc}')
            if len(self.calls)==call_count:self.calls.append({'kind':'decision','prompt':data,'error':f'{type(exc).__name__}: {exc}','usage':None,'cost':None})
            return AssistantMessage.text('I cannot complete the request with the available information.'),state
