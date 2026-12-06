"""A2 experimental adapter: native calls plus a generic delegated count skill."""
import json
from tau2.data_model.message import AssistantMessage,UserMessage,ToolMessage,MultiToolMessage,ToolCall
from tulga.adapters.tau2.context_agent import ContextTauAgent
from tulga.runtime.unified.skills import SkillExecutor,SkillPlanner
from tulga.runtime.unified.composite import CompositeExecution

class HybridTauAgent(ContextTauAgent):
 def __init__(self,tools,domain_policy,client):
  super().__init__(tools,domain_policy,client);self.skill_calls=[]
 def generate_next_message(self,message,state):
  executor=SkillExecutor(state.runtime,self.planner);messages=message.tool_messages if isinstance(message,MultiToolMessage) else [message]
  validators={}
  for tool in self.tools:
   def validate(args,t=tool):
    if not isinstance(args,dict) or set(args)-set(t.params.model_fields):raise ValueError('invalid arguments')
    return t.params.model_validate(args,strict=True).model_dump(exclude_unset=True)
   validators[tool.name]=validate
  composite=CompositeExecution(state.runtime,self.planner,validators)
  for m in messages:
   state.history.append(m.model_dump(mode='json',exclude_none=True,exclude={'usage','cost','timestamp','raw_data'}))
   if isinstance(m,ToolMessage):
    matches=[(i,s) for i,s in composite.state.items() if s.get('pending')==m.id and s['status']=='waiting']
    if matches:
     sid,s=matches[0];composite.receive_result(sid,m.id,m.content,bool(m.error));result=composite.advance(sid)
     if result['kind']=='completed':composite.finish(sid,[s['steps'][-1]['output']]);self.skill_calls.append({'skill':'retrieve_and_count','status':'completed','id':sid})
     else:self.skill_calls.append({'skill':'retrieve_and_count','status':result['kind'],'id':sid})
    else:executor.receive_delegated(m.id,m.content,bool(m.error))
   elif isinstance(m,UserMessage):state.runtime.receive_observation({'id':'user_'+str(len(state.history)),'role':'user','content':m.content})
  ctx=state.runtime.build_context('tau','next action');data={'instruction':'Follow the policy. Return JSON: {"kind":"tool","name":"...","arguments":{...}}, or {"kind":"respond","text":"..."}, or {"kind":"skill","name":"retrieve_and_count","tool":"...","arguments":{...},"path":[...]}. The skill invokes the chosen native tool, counts the collection at path in its result, and exports the count. Use only if that computation is useful.', 'policy':self.domain_policy,'native_actions':[t.openai_schema for t in self.tools],'runtime_context':ctx,'visible_history':state.history}
  try:
   reply=self.context_client.complete(json.dumps(data,ensure_ascii=False,default=str));self.calls.append({'kind':'decision','usage':{'prompt_tokens':reply.input_tokens,'completion_tokens':reply.output_tokens},'reasoning_tokens':((reply.raw or {}).get('usage',{}).get('output_tokens_details') or {}).get('reasoning_tokens'),'latency':reply.latency_seconds,'prompt':self.context_client.last_prompt,'output':reply.text,'cost':None});text=reply.text.strip()
   if text.startswith('```'):text=text.split('\n',1)[1].rsplit('```',1)[0]
   d=json.loads(text)
   if d.get('kind')=='respond' and isinstance(d.get('text'),str):out=AssistantMessage.text(d['text'])
   elif d.get('kind')=='tool':
    req=executor.delegate('tau',d['name'],d['arguments'],validators[d['name']]);out=AssistantMessage.text('',tool_calls=[ToolCall(id=req['id'],name=req['name'],arguments=req['arguments'],requestor='assistant')])
   elif d.get('kind')=='skill' and d.get('name')=='retrieve_and_count':
    path=d.get('path');
    if not isinstance(path,list):raise ValueError('path required')
    import uuid
    sid='skill_'+uuid.uuid4().hex;frame=sid;raw=sid+':raw';count=sid+':count';state.runtime.create_subtask('tau','Retrieve a collection and count it',outputs=[count],task_id=frame)
    steps=[{'kind':'external','name':d['tool'],'arguments':d['arguments'],'output':raw},{'kind':'expression','output':count,'expression':{'op':'count','args':[{'ref':{'binding':raw,'path':path}}]}}]
    composite.start(sid,frame,steps);req=composite.advance(sid)['request'];self.skill_calls.append({'skill':'retrieve_and_count','status':'started','id':sid});out=AssistantMessage.text('',tool_calls=[ToolCall(id=req['id'],name=req['name'],arguments=req['arguments'],requestor='assistant')])
   else:raise ValueError('invalid decision')
   state.history.append(out.model_dump(mode='json',exclude_none=True));return out,state
  except Exception as exc:self.errors.append(f'{type(exc).__name__}: {exc}');return AssistantMessage.text('I cannot complete the request with the available information.'),state
