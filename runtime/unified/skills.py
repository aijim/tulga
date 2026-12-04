"""Skill composition over the existing task, binding and event runtime."""
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime
import json,uuid
from pydantic import BaseModel,ConfigDict,Field
from agent.validator import validate_value
from runtime.unified.events import EventManager
from runtime.unified.redaction import redact
from workflows.meeting_feedback import report

@dataclass(frozen=True)
class Skill:
    name:str
    description:str
    inputs:dict
    output_type:str
    outcomes:tuple=('completed','waiting','clarification','failed')

SKILLS={s.name:s for s in [
 Skill('request_information','Request typed information from one recipient',{'recipient':'str','requirement':'str','expected_type':'str','question':'str'},'json'),
 Skill('collect_information','Request typed information from each recipient until all reply or deadline',{'recipients':'list','requirement':'str','expected_type':'str','question':'str','deadline':'str'},'list'),
 Skill('calculate','Sum numeric values or weighted record fields; unit=minor_currency requires exact integer minor units',{'values':'list'},'number'),
 Skill('interpret_information','Interpret collected information using the stated requirement',{'observations':'list','requirement':'str','expected_type':'str'},'json'),
 Skill('notify','Send a message without requiring a reply',{'recipient':'str','text':'str'},'dict'),
 Skill('generate_artifact','Write a feedback spreadsheet',{'attendees':'list','responses':'list','path':'str'},'dict')]}

class Step(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    id:str=Field(min_length=1);skill:str;goal:str;inputs:dict;output:str;depends_on:list[str]=Field(default_factory=list)
class SkillPlan(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    steps:list[Step]=Field(min_length=1,max_length=30)

class SkillPlanner:
    def __init__(self,client):self.client=client;self.traces=[]
    def plan(self,instruction):
        prompt={'instruction':'Compose only registered skills. Return JSON matching schema. Inputs may refer to prior step outputs as {"$output":"name"}. Use explicit dependencies. Use calculate for numerical totals; use integer minor units and unit=minor_currency for money. Do not ask semantic interpretation to calculate totals. No runtime IDs or message IDs. For spreadsheets inputs must include attendees, responses, path.','user_task':instruction,'skills':[s.__dict__ for s in SKILLS.values()],'schema':SkillPlan.model_json_schema()}
        try:reply=self.client.complete(json.dumps(prompt,ensure_ascii=False))
        except Exception as exc:
            self.traces.append({'purpose':'skill_plan','prompt':redact(prompt),'error':redact(f'{type(exc).__name__}: {exc}')});raise
        trace={'purpose':'skill_plan','prompt':redact(prompt),'output':redact(reply.text),'usage':{'input_tokens':reply.input_tokens,'output_tokens':reply.output_tokens,'reasoning_tokens':((reply.raw or {}).get('usage',{}).get('output_tokens_details') or {}).get('reasoning_tokens')},'latency_seconds':reply.latency_seconds,'model_id':(reply.raw or {}).get('model')};self.traces.append(trace)
        try:
            import re
            text=reply.text.strip();m=re.fullmatch(r'```(?:json)?\s*([\s\S]*?)\s*```',text);return SkillPlan.model_validate(json.loads(m.group(1) if m else text))
        except Exception as exc:trace['error']=redact(str(exc));raise
    def interpret(self,observation,requirement,expected_type):
        prompt={'instruction':'Extract only supported information from this reply. Return JSON {"status":"resolved|clarify","value":...,"question":...}. Never guess.','requirement':requirement,'expected_type':expected_type,'observation':observation}
        try:reply=self.client.complete(json.dumps(prompt,ensure_ascii=False))
        except Exception as exc:
            self.traces.append({'purpose':'interpretation','prompt':redact(prompt),'error':redact(f'{type(exc).__name__}: {exc}')});raise
        trace={'purpose':'interpretation','prompt':redact(prompt),'output':redact(reply.text),'usage':{'input_tokens':reply.input_tokens,'output_tokens':reply.output_tokens,'reasoning_tokens':((reply.raw or {}).get('usage',{}).get('output_tokens_details') or {}).get('reasoning_tokens')},'latency_seconds':reply.latency_seconds,'model_id':(reply.raw or {}).get('model')};self.traces.append(trace)
        try:
            import re
            text=reply.text.strip();m=re.fullmatch(r'```(?:json)?\s*([\s\S]*?)\s*```',text);result=json.loads(m.group(1) if m else text)
            if result.get('status') not in ('resolved','clarify'):raise ValueError('invalid interpretation')
            return result
        except Exception as exc:trace['error']=redact(str(exc));raise

class SkillExecutor:
    def __init__(self,runtime,planner,send_fn=None,notify_fn=None):
        self.r=runtime;self.planner=planner;self.send_fn=send_fn;self.notify_fn=notify_fn;self.events=EventManager(runtime);self.state=runtime.agent_state.setdefault('__skills__',{'plans':{},'steps':{},'traces':[],'errors':[]})
    def delegate(self,frame_id,name,arguments,validator):
        """Validate and yield an externally executed action, retaining a snapshot-safe continuation."""
        if self.r.frames[frame_id].status!='active':raise ValueError('frame must be active')
        validated=validator(arguments);eid='ext_'+uuid.uuid4().hex;bid=eid+':result'
        self.r.create_binding(frame_id,{'id':bid,'name':'Result of '+name,'data_type':'json'})
        self.state.setdefault('pending',{})[eid]={'frame':frame_id,'action':name,'arguments':validated,'binding':bid,'status':'waiting'}
        self.r.suspend_task(frame_id,{'execution_id':eid});return {'id':eid,'name':name,'arguments':validated}
    def receive_delegated(self,execution_id,content,error=False):
        pending=self.state.get('pending',{}).get(execution_id)
        if pending is None:raise KeyError('unknown execution')
        if pending['status']!='waiting':
            if pending.get('content')!=content or pending.get('error')!=error:raise ValueError('conflicting duplicate result')
            return False
        frame=pending['frame'];observation={'id':'result:'+execution_id,'execution_id':execution_id,'content':content,'error':error}
        self.r.resume_task(frame,observation)
        if error:self.r.invalidate_binding(frame,pending['binding'],'external action failed')
        else:
            try:value=json.loads(content)
            except (ValueError,TypeError):value=content
            self.r.resolve_binding(frame,pending['binding'],value,{'observation_id':observation['id'],'action':pending['action']})
        pending.update(status='failed' if error else 'completed',content=content,error=error)
        return True
    def _trace(self,fn,*args):
        before=len(self.planner.traces)
        try:return fn(*args)
        finally:self.state['traces'].extend(deepcopy(self.planner.traces[before:]))
    def submit(self,instruction,task_id=None):
        plan=self._trace(self.planner.plan,instruction)
        try:return self.install(instruction,plan,task_id)
        except Exception as exc:
            self.state['errors'].append({'phase':'plan_validation','plan':plan.model_dump(mode='json'),'error':f'{type(exc).__name__}: {exc}'});raise
    def install(self,instruction,plan,task_id=None,constraints=None):
        plan=SkillPlan.model_validate(plan) if isinstance(plan,dict) else plan
        ids=[s.id for s in plan.steps];outputs=[s.output for s in plan.steps]
        if len(set(ids))!=len(ids) or len(set(outputs))!=len(outputs):raise ValueError('duplicate step or output')
        done=set();ancestors={}
        for s in plan.steps:
            if s.skill not in SKILLS or not set(s.depends_on)<=done:raise ValueError('unknown skill or non-topological dependency')
            required=set(SKILLS[s.skill].inputs);optional={'deadline','constraints'} if s.skill=='request_information' else {'field','weight_field','unit'} if s.skill=='calculate' else set()
            if not required<=set(s.inputs) or set(s.inputs)-required-optional:raise ValueError('skill input contract mismatch')
            inherited=set(s.depends_on)
            for dep in s.depends_on:inherited.update(ancestors[dep])
            ancestors[s.id]=inherited
            for val in s.inputs.values():
                if isinstance(val,dict) and set(val)=={'$output'}:
                    producer=next((x for x in plan.steps if x.output==val['$output']),None)
                    if producer is None or producer.id not in inherited:raise ValueError('output producer must be a dependency')
            done.add(s.id)
        root=self.r.create_task(instruction,constraints=constraints,task_id=task_id or 'skill_'+uuid.uuid4().hex)
        self.state['plans'][root]=plan.model_dump(mode='json');return root
    def _resolve_inputs(self,root,step):
        result={}
        for k,v in step['inputs'].items():
            if isinstance(v,dict) and set(v)=={'$output'}:v=self.r.retrieve_binding(root,root+':'+v['$output']).value
            validate_value(SKILLS[step['skill']].inputs.get(k,{'deadline':'str','constraints':'list','field':'str','weight_field':'str','unit':'str'}.get(k,'json')),v);result[k]=deepcopy(v)
        return result
    def _send(self,fid,recipient,question,key):
        if self.send_fn is not None:return self.send_fn(fid,recipient,question,key)
        return self.r.execute_action(fid,'send_message',{'recipient':recipient,'text':question,'key':key},idempotency_key=key)
    def _consume_inference(self,fid):
        root=next((x for x in [fid]+self.r.ancestors(fid) if x in self.state['plans']),None)
        budget=self.state.get('budgets',{}).get(root)
        if budget is not None:
            if budget['remaining']<=0:raise RuntimeError('skill inference budget exhausted')
            budget['remaining']-=1;budget['calls']+=1
    def _requirement(self,fid,requirement):
        constraints=[]
        for frame in reversed([fid]+self.r.ancestors(fid)):
            for item in self.r.frames[frame].constraints:
                if item not in constraints:constraints.append(item)
        return requirement if not constraints else requirement+'\nApplicable constraints: '+json.dumps(constraints,ensure_ascii=False)
    def _request(self,fid,recipient,question,requirement,expected,output,deadline=None):
        state=self.state['steps'].setdefault(fid,{'phase':'new','attempt':0})
        if state['phase']=='new':
            if state.get('attempt',0)>=2:raise ValueError('information request clarification limit exceeded')
            state['attempt']=state.get('attempt',0)+1;key=f'{fid}:request:{state["attempt"]}';result=self._send(fid,recipient,question,key)
            reply_type=result.get('reply_event_type','message_received');match={'correlation_id':result['message_id']}
            if reply_type=='tool_result':match['task_id']=fid
            self.events.subscribe(key,fid,reply_type,match,output);state.update(phase='waiting',recipient=recipient,requirement=requirement,expected=expected,output=output,question=question,subscription=key)
            if deadline and 'timer' not in state:
                timer=fid+':deadline';self.events.add_timer(timer,fid,deadline);state['timer']=timer
            return
        if state['phase']=='waiting' and self.r.frames[fid].status=='active':
            event=next((e for e in reversed(self.r.frames[fid].history) if e['kind']=='resumed'),None)
            if not event:raise ValueError('resumed without observation')
            obs=self.r.retrieve_observation(event['data']['observation_id']);payload=obs['event']['payload']
            if obs['event']['type']=='tool_result':
                result=payload.get('result') or {}
                if result.get('status')!='completed':raise ValueError('information request failed or timed out')
                reply=result.get('value');payload={'text':reply.get('msg')} if isinstance(reply,dict) and isinstance(reply.get('msg'),str) else reply
            self._consume_inference(fid)
            proposal=self._trace(self.planner.interpret,payload,self._requirement(fid,requirement),expected)
            if proposal.get('status')=='clarify':state['phase']='new';state['question']=proposal.get('question') or question;return
            value=proposal.get('value');validate_value(expected,value)
            self.r.resolve_binding(fid,output,value,{'observation_id':obs['id']});self.r.complete_task(fid);state['phase']='completed'
    def run_until_idle(self,now=None,max_steps=100):
        if now:self.events.fire_due(now)
        self.events.process_pending();steps=0
        while steps<max_steps:
            if now:self.events.fire_due(now)
            progress=False
            for root,plan in self.state['plans'].items():
                if self.r.frames[root].status!='active':continue
                for step in plan['steps']:
                    fid=root+':'+step['id'];bid=root+':'+step['output']
                    if fid not in self.r.frames:
                        if any(root+':'+x not in self.r.frames or self.r.frames[root+':'+x].status!='completed' for x in step['depends_on']):continue
                        args=self._resolve_inputs(root,step);self.r.create_subtask(root,step['goal'],outputs=[bid],task_id=fid);self.r.create_binding(fid,{'id':bid,'name':step['output'],'data_type':SKILLS[step['skill']].output_type,'visibility':'descendants'});self.state['steps'][fid]={'phase':'new','args':args,'source_bindings':[root+':'+v['$output'] for v in step['inputs'].values() if isinstance(v,dict) and set(v)=={'$output'}]}
                    f=self.r.frames[fid];st=self.state['steps'][fid];args=st['args']
                    if f.status in ('completed','cancelled') or st['phase']=='failed':continue
                    try:
                        if step['skill']=='request_information':
                            if st.get('timer') and self.events.state['timers'][st['timer']]['fired']:
                                self.r.cancel_task(fid,'information deadline reached');st['phase']='failed';self.state['errors'].append({'frame':fid,'error':'information deadline reached'});progress=True
                            elif f.status=='active':
                                requirement=args['requirement']
                                if args.get('constraints'):requirement+='; constraints: '+json.dumps(args['constraints'],ensure_ascii=False)
                                self._request(fid,args['recipient'],st.get('question',args['question']),requirement,args['expected_type'],bid,args.get('deadline'));progress=True
                        elif step['skill']=='collect_information':
                            if st['phase']=='new':
                                names=args['recipients']
                                if len(set(names))!=len(names) or any(not isinstance(n,str) or not n for n in names):raise ValueError('invalid recipients')
                                st.update(phase='collecting',children=[])
                                for i,name in enumerate(names):
                                    child=fid+':'+str(i);out=child+':value';self.r.create_subtask(fid,'Collect '+args['requirement'],outputs=[out],task_id=child);self.r.create_binding(child,{'id':out,'name':'response','data_type':args['expected_type']});self.state['steps'][child]={'phase':'new'};st['children'].append({'frame':child,'binding':out,'name':name})
                                st['timer']=fid+':deadline';self.events.add_timer(st['timer'],fid,args['deadline']);progress=True
                            for child in st['children']:
                                cf=self.r.frames[child['frame']]
                                if cf.status=='active' and self.state['steps'][child['frame']]['phase']!='failed':self._request(child['frame'],child['name'],self.state['steps'][child['frame']].get('question',args['question']),args['requirement'],args['expected_type'],child['binding']);progress=True
                            if any(self.state['steps'][c['frame']]['phase']=='failed' for c in st['children']):raise ValueError('collection child failed')
                            due=self.events.state['timers'][st['timer']]['fired']
                            if due or all(self.r.frames[c['frame']].status=='completed' for c in st['children']):
                                rows=[]
                                for child in st['children']:
                                    cf=self.r.frames[child['frame']]
                                    if cf.status=='completed':value=self.r.retrieve_binding(fid,child['binding']).value
                                    else:self.r.cancel_task(child['frame'],'deadline');value=None
                                    rows.append({'name':child['name'],'value':value})
                                sources=[c['binding'] for c in st['children'] if self.r.frames[c['frame']].status=='completed']
                                self.r.resolve_binding(fid,bid,rows,{'skill':'collect_information','source_bindings':sources,'partial':len(sources)!=len(st['children'])});self.r.complete_task(fid);progress=True
                        elif f.status=='active':
                            if step['skill']=='calculate':
                                records=args['values'];values=records;field=args.get('field');weight_field=args.get('weight_field')
                                if len(records)>10000:raise ValueError('too many calculation records')
                                if field is not None:
                                    if not field or any(not isinstance(x,dict) or field not in x for x in values):raise ValueError('numeric field missing from record')
                                    values=[x[field] for x in values]
                                if weight_field is not None:
                                    if field is None or not weight_field or any(not isinstance(x,dict) or weight_field not in x for x in records):raise ValueError('weight field missing from record')
                                    weights=[x[weight_field] for x in records]
                                    if any(type(x) not in (int,float) for x in weights):raise TypeError('numeric weight required')
                                else:weights=None
                                if any(type(x) not in (int,float) for x in values):raise TypeError('numeric list required')
                                unit=args.get('unit','number')
                                if unit not in ('number','minor_currency'):raise ValueError('unknown calculation unit')
                                if unit=='minor_currency' and (any(type(x) is not int for x in values) or (weights is not None and any(type(x) is not int for x in weights))):raise TypeError('currency and quantities require integers')
                                value=sum(x*y for x,y in zip(values,weights)) if weights is not None else sum(values)
                            elif step['skill']=='interpret_information':
                                if any(isinstance(x,dict) and 'value' in x and x['value'] is None for x in args['observations']):raise ValueError('cannot interpret an incomplete collection')
                                self._consume_inference(fid);proposal=self._trace(self.planner.interpret,args['observations'],self._requirement(fid,args['requirement']),args['expected_type'])
                                if proposal.get('status')!='resolved':raise ValueError('semantic interpretation requires clarification')
                                value=proposal.get('value');validate_value(args['expected_type'],value)
                            elif step['skill']=='notify':
                                if self.notify_fn is None:raise ValueError('notification capability unavailable')
                                value=self.notify_fn(fid,args['recipient'],args['text'],fid+':notify')
                                if not isinstance(value,dict):raise ValueError('invalid notification result')
                            else:
                                by_name={r['name']:r['value'] for r in args['responses']};rows=[]
                                for n in args['attendees']:
                                    v=by_name.get(n);v=v if isinstance(v,dict) else {}
                                    if v and (not isinstance(v.get('feedback'),str) or type(v.get('score')) is not int or not 1<=v['score']<=5):raise ValueError('invalid feedback record')
                                    rows.append({'name':n,'feedback':v.get('feedback'),'score':v.get('score')})
                                value=report(args['path'],rows)
                            self.r.resolve_binding(fid,bid,value,{'skill':step['skill'],'source_bindings':deepcopy(st.get('source_bindings',[]))});self.r.complete_task(fid);progress=True
                    except Exception as exc:
                        self.state['errors'].append({'frame':fid,'error':redact(f'{type(exc).__name__}: {exc}')});st['phase']='failed'
                        if step['skill']=='collect_information':
                            for child in st.get('children',[]):
                                if self.r.frames[child['frame']].status not in ('completed','cancelled'):self.r.cancel_task(child['frame'],'collection failed')
                            if self.r.frames[fid].status not in ('completed','cancelled'):self.r.cancel_task(fid,'collection failed')
                    steps+=1
                    if steps>=max_steps:break
                if all(root+':'+s['id'] in self.r.frames and self.r.frames[root+':'+s['id']].status=='completed' for s in plan['steps']):
                    outputs=[root+':'+plan['steps'][-1]['output']];self.r.complete_task(root,outputs);progress=True
            if not progress:break
        return {'steps':steps,'errors':deepcopy(self.state['errors'])}
