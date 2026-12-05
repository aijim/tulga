"""Skill composition over the existing task, binding and event runtime."""
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime,timedelta,timezone
import json,uuid,hashlib
from pydantic import BaseModel,ConfigDict,Field
from agent.validator import validate_value,validate_type
from runtime.unified.events import EventManager
from runtime.unified.redaction import redact
from runtime.unified.core import ActionExecutionError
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
 Skill('native_action','Invoke a registered synchronous native action',{'name':'str','arguments':'dict'},'dict'),
 Skill('generate_artifact','Write a feedback spreadsheet',{'attendees':'list','responses':'list','path':'str'},'dict')]}

def _contains_missing_response(value):
    if isinstance(value,dict):
        return ('value' in value and value['value'] is None) or any(_contains_missing_response(v) for v in value.values())
    if isinstance(value,list):return any(_contains_missing_response(v) for v in value)
    return False

class Step(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    id:str=Field(min_length=1);skill:str;goal:str;inputs:dict;output:str;depends_on:list[str]=Field(default_factory=list)
class SkillPlan(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    steps:list[Step]=Field(min_length=1,max_length=30)
    complete:bool=True

class SkillPlanner:
    def __init__(self,client):self.client=client;self.traces=[]
    def plan(self,instruction,context=None,native_actions=None,validation_error=None):
        contracts=[{**s.__dict__,'preconditions':'Inputs must satisfy the declared types and authorized capability contracts.','asynchronous':s.name in ('request_information','collect_information')} for s in SKILLS.values()]
        prompt={'instruction':'Compose registered skills and synchronous native actions. Return JSON matching schema. expected_type must be one of str, int, number, bool, dict, list, json, entityref, or list[TYPE]; put semantic field requirements in requirement, not in the type. Inputs may refer to prior step outputs as {"$output":"name"}; use explicit dependencies. For native_action use name and arguments; never put credentials in arguments. Discovery must precede messaging. Omit collection deadline to use the runtime default. Use calculate for numerical totals and integer minor units for money. Set complete=false only if a further plan fragment requires information not yet available. Do not invent observations, runtime IDs or message IDs.','user_task':instruction,'skills':contracts,'native_actions':native_actions or [],'context':context or {},'validation_error':validation_error,'schema':SkillPlan.model_json_schema()}
        prompt['instruction']+=' Prefer registered deterministic capabilities for exact arithmetic, filtering, grouping, aggregation and artifact edits. Use semantic interpretation for ambiguity and qualitative synthesis; do not replace available deterministic computation with mental arithmetic.'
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
    def __init__(self,runtime,planner,send_fn=None,notify_fn=None,native_fn=None,replan_fn=None):
        self.r=runtime;self.planner=planner;self.send_fn=send_fn;self.notify_fn=notify_fn;self.native_fn=native_fn;self.replan_fn=replan_fn;self.events=EventManager(runtime);self.state=runtime.agent_state.setdefault('__skills__',{'plans':{},'steps':{},'traces':[],'errors':[]})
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
    def validate_plan(self,plan,root=None,archived=None):
        plan=SkillPlan.model_validate(plan) if isinstance(plan,dict) else plan
        ids=[s.id for s in plan.steps];outputs=[s.output for s in plan.steps]
        if len(set(ids))!=len(ids) or len(set(outputs))!=len(outputs):raise ValueError('duplicate step or output')
        archived=archived or [];done=set();ancestors={}
        for old in archived:
            inherited=set(old.get('depends_on',[]))
            for dep in old.get('depends_on',[]):inherited.update(ancestors.get(dep,set()))
            ancestors[old['id']]=inherited;done.add(old['id'])
        if set(ids)&done:raise ValueError('step ID already exists in completed history')
        for s in plan.steps:
            if s.skill not in SKILLS or not set(s.depends_on)<=done:raise ValueError('unknown skill or non-topological dependency')
            required=set(SKILLS[s.skill].inputs);optional={'deadline','constraints'} if s.skill=='request_information' else {'field','weight_field','unit'} if s.skill=='calculate' else set()
            if s.skill=='collect_information':required.discard('deadline');optional={'deadline'}
            if not required<=set(s.inputs) or set(s.inputs)-required-optional:raise ValueError('skill input contract mismatch')
            if s.skill=='native_action':
                name=s.inputs.get('name');action=self.r.registry.actions.get(name) if isinstance(name,str) else None
                if action is None or action.reply_event_type:raise ValueError('native action must be a registered synchronous action')
                args=s.inputs.get('arguments')
                if not isinstance(args,dict) or set(args)!=set(action.inputs):raise ValueError('native action input contract mismatch')
                for key,value in args.items():
                    if not list(self._references(value)):validate_value(action.inputs[key],value)
                if name=='calculate_exact' and isinstance(args.get('spec_json'),str):
                    # Static pure arithmetic specs can fail at plan validation,
                    # before any of that fragment's external actions execute.
                    from runtime.data_processing.arithmetic import calculate_exact
                    calculate_exact(args['spec_json'])
            inherited=set(s.depends_on)
            for dep in s.depends_on:inherited.update(ancestors[dep])
            ancestors[s.id]=inherited
            for ref in self._references(s.inputs):
                    producer=next((x for x in plan.steps if x.output==ref),None)
                    prior_producer=next((x for x in archived if x['output']==ref),None)
                    if producer is None:
                        if prior_producer and prior_producer['id'] not in inherited:raise ValueError('output producer must be a dependency')
                        try:b=self.r.retrieve_binding(root,root+':'+ref) if root else None
                        except (KeyError,PermissionError):b=None
                        if b is None or b.resolution!='resolved' or b.validity!='valid':raise ValueError('output reference must name a prior producer or resolved partial output')
                    elif producer.id not in inherited:raise ValueError('output producer must be a dependency')
            for key,value in s.inputs.items():
                if not list(self._references(value)):validate_value(SKILLS[s.skill].inputs.get(key,{'deadline':'str','constraints':'list','field':'str','weight_field':'str','unit':'str'}.get(key,'json')),value)
            expected=s.inputs.get('expected_type')
            if isinstance(expected,str):
                validate_type(expected)
            recipients=s.inputs.get('recipients')
            if isinstance(recipients,list) and not list(self._references(recipients)) and (not recipients or len(recipients)>50 or any(not isinstance(n,str) or not n for n in recipients) or len(set(recipients))!=len(recipients)):raise ValueError('invalid recipients')
            done.add(s.id)
        return plan
    def install(self,instruction,plan,task_id=None,constraints=None,completion_contract=None):
        plan=self.validate_plan(plan)
        if completion_contract is not None and (not isinstance(completion_contract,dict) or set(completion_contract)-{'outputs','checks'} or not isinstance(completion_contract.get('outputs',[]),list) or not isinstance(completion_contract.get('checks',[]),list)):raise ValueError('invalid completion contract')
        root=self.r.create_task(instruction,constraints=constraints,task_id=task_id or 'skill_'+uuid.uuid4().hex)
        self.state['plans'][root]=plan.model_dump(mode='json');self.state.setdefault('completion_contracts',{})[root]=deepcopy(completion_contract);self.state.setdefault('plan_metrics',{})[root]={'max_active_steps':len(plan.steps),'fragments':1};return root
    def extend(self,root,fragment):
        if root not in self.state['plans'] or self.r.frames[root].status!='active':raise ValueError('active skill plan required')
        fragment=SkillPlan.model_validate(fragment) if isinstance(fragment,dict) else fragment
        for step in fragment.steps:
            if self.r.store.contains(root+':'+step.output):raise ValueError('output binding already exists or is archived; choose a new output name')
        for outcome in self.state.get('outcomes',{}).get(root,[]):
            for step in fragment.steps:
                if outcome.get('uncertain_side_effect') and step.skill==outcome.get('failed_action') and step.skill in ('notify','request_information','collect_information'):
                    raise ValueError('uncertain communication requires reconciliation; do not repeat it')
                if step.skill=='native_action' and step.inputs.get('name')==outcome.get('failed_action'):
                    signature=hashlib.sha256(json.dumps(step.inputs.get('arguments'),sort_keys=True,default=str).encode()).hexdigest()
                    if outcome.get('uncertain_side_effect') or signature==outcome.get('argument_hash'):
                        raise ValueError('failed external action requires a changed authorized procedure or reconciliation; do not repeat it')
        if any(root+':'+s.id in self.r.frames for s in fragment.steps):raise ValueError('new plan step IDs must not reuse existing frames')
        prior=self.state['plans'][root]
        completed=[s for s in prior['steps'] if root+':'+s['id'] in self.r.frames and self.r.frames[root+':'+s['id']].status=='completed']
        active=[s for s in prior['steps'] if s not in completed]
        history=self.state.setdefault('archived_steps',{}).get(root,[])+deepcopy(completed)
        combined={'steps':active+[s.model_dump(mode='json') for s in fragment.steps],'complete':fragment.complete}
        validated=self.validate_plan(combined,root=root,archived=history)
        self.state.setdefault('archived_steps',{})[root]=history;self.state['plans'][root]=validated.model_dump(mode='json')
        metrics=self.state.setdefault('plan_metrics',{}).setdefault(root,{'max_active_steps':0,'fragments':0});metrics['max_active_steps']=max(metrics['max_active_steps'],len(validated.steps));metrics['fragments']+=1
    @staticmethod
    def _references(value):
        if isinstance(value,dict):
            if set(value)=={'$output'}:yield value['$output']
            else:
                for v in value.values():yield from SkillExecutor._references(v)
        elif isinstance(value,list):
            for v in value:yield from SkillExecutor._references(v)
    def _resolve_inputs(self,root,step):
        def resolve(value):
            if isinstance(value,dict):
                if set(value)=={'$output'}:return self.r.retrieve_binding(root,root+':'+value['$output']).value
                return {k:resolve(v) for k,v in value.items()}
            if isinstance(value,list):return [resolve(v) for v in value]
            return value
        inputs=deepcopy(step['inputs'])
        # Table operations take a binding identifier rather than a serialized
        # table. Preserve normal $output hydration for every other argument.
        if step['skill']=='native_action' and inputs.get('name') in ('process_table','parse_csv_table','table_to_rows'):
            for key in ('binding','right_binding'):
                value=inputs.get('arguments',{}).get(key)
                if isinstance(value,dict) and set(value)=={'$output'}:
                    self.r.retrieve_binding(root,root+':'+value['$output'])
                    inputs['arguments'][key]=root+':'+value['$output']
        result={}
        for k,v in inputs.items():
            v=resolve(v)
            validate_value(SKILLS[step['skill']].inputs.get(k,{'deadline':'str','constraints':'list','field':'str','weight_field':'str','unit':'str'}.get(k,'json')),v);result[k]=deepcopy(v)
        if step['skill']=='collect_information' and 'deadline' not in result:result['deadline']=(datetime.now(timezone.utc)+timedelta(minutes=5)).isoformat()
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
            # The subscription already correlates this event with one recipient;
            # supply that evidence to the interpreter without implying it saw
            # the other recipients' replies.
            payload={'sender':recipient,'response':payload}
            self._consume_inference(fid)
            one_reply='Interpret only the response from '+recipient+'; other recipients are handled independently. '+requirement
            proposal=self._trace(self.planner.interpret,payload,self._requirement(fid,one_reply),expected)
            if proposal.get('status')=='clarify':state['phase']='new';state['question']=proposal.get('question') or question;return
            value=proposal.get('value');validate_value(expected,value)
            self.r.resolve_binding(fid,output,value,{'observation_id':obs['id']});self.r.complete_task(fid);state['phase']='completed'
    def run_until_idle(self,now=None,max_steps=100,deadline_at=None):
        if deadline_at is not None:
            deadline=datetime.fromisoformat(deadline_at.replace('Z','+00:00'))
            if deadline.tzinfo is None:raise ValueError('deadline must include timezone')
        def expired():return deadline_at is not None and datetime.now(timezone.utc)>=deadline
        def result(steps):return {'steps':steps,'errors':deepcopy(self.state['errors']),'completion_assessments':deepcopy(self.state.get('completion_assessments',{})),'deadline_reached':expired()}
        if expired():return result(0)
        if now:self.events.fire_due(now)
        self.events.process_pending();steps=0
        while steps<max_steps:
            if now:self.events.fire_due(now)
            progress=False
            for root,plan in self.state['plans'].items():
                if expired():return result(steps)
                if self.r.frames[root].status!='active':continue
                for step in plan['steps']:
                    if expired():return result(steps)
                    fid=root+':'+step['id'];bid=root+':'+step['output']
                    if fid not in self.r.frames:
                        if any(root+':'+x not in self.r.frames or self.r.frames[root+':'+x].status!='completed' for x in step['depends_on']):continue
                        direct=step['skill']=='native_action'
                        self.r.create_subtask(root,step['goal'],outputs=[] if direct else [bid],task_id=fid)
                        self.r.create_binding(root if direct else fid,{'id':bid,'name':step['output'],'data_type':'json' if direct else SKILLS[step['skill']].output_type,'visibility':'descendants'})
                        self.state['steps'][fid]={'phase':'new','args':None,'source_bindings':[root+':'+v for v in self._references(step['inputs'])]}
                    f=self.r.frames[fid];st=self.state['steps'][fid];args=st['args']
                    if f.status in ('completed','cancelled') or st['phase']=='failed':continue
                    try:
                        if args is None:args=self._resolve_inputs(root,step);st['args']=args
                        if step['skill']=='request_information':
                            if st.get('timer') and self.events.state['timers'][st['timer']]['fired']:
                                self.r.cancel_task(fid,'information deadline reached');st['phase']='failed';self.state['errors'].append({'frame':fid,'error':'information deadline reached'});progress=True
                            elif f.status=='active':
                                requirement=args['requirement']
                                if args.get('constraints'):requirement+='; constraints: '+json.dumps(args['constraints'],ensure_ascii=False)
                                self._request(fid,args['recipient'],st.get('question',args['question']),requirement,args['expected_type'],bid,args.get('deadline'));progress=True
                        elif step['skill']=='collect_information':
                            if st['phase']=='new':
                                deadline=datetime.fromisoformat(args['deadline'].replace('Z','+00:00'))
                                if deadline.tzinfo is None or deadline<=datetime.now(timezone.utc):raise ValueError('collection deadline must be in the future')
                                names=args['recipients']
                                if len(set(names))!=len(names) or any(not isinstance(n,str) or not n for n in names):raise ValueError('invalid recipients')
                                st.update(phase='collecting',children=[])
                                for i,name in enumerate(names):
                                    child=fid+':'+str(i);out=child+':value';self.r.create_subtask(fid,'Collect '+args['requirement'],outputs=[out],task_id=child);self.r.create_binding(child,{'id':out,'name':'response','data_type':args['expected_type']});self.state['steps'][child]={'phase':'new'};st['children'].append({'frame':child,'binding':out,'name':name})
                                st['timer']=fid+':deadline';self.events.add_timer(st['timer'],fid,args['deadline']);progress=True
                            for child in st['children']:
                                if expired():return result(steps)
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
                                if _contains_missing_response(args['observations']):raise ValueError('cannot interpret an incomplete collection')
                                self._consume_inference(fid);proposal=self._trace(self.planner.interpret,args['observations'],self._requirement(fid,args['requirement']),args['expected_type'])
                                if proposal.get('status')!='resolved':raise ValueError('semantic interpretation requires clarification')
                                value=proposal.get('value');validate_value(args['expected_type'],value)
                            elif step['skill']=='notify':
                                if self.notify_fn is None:raise ValueError('notification capability unavailable')
                                value=self.notify_fn(fid,args['recipient'],args['text'],fid+':notify')
                                if not isinstance(value,dict):raise ValueError('invalid notification result')
                            elif step['skill']=='native_action':
                                if self.native_fn is None:raise ValueError('native action capability unavailable')
                                value=self.native_fn(fid,args['name'],args['arguments'],fid+':native')
                                if not isinstance(value,dict):raise ValueError('native action must return a result object')
                            else:
                                by_name={r['name']:r['value'] for r in args['responses']};rows=[]
                                for n in args['attendees']:
                                    v=by_name.get(n);v=v if isinstance(v,dict) else {}
                                    if v and (not isinstance(v.get('feedback'),str) or type(v.get('score')) is not int or not 1<=v['score']<=5):raise ValueError('invalid feedback record')
                                    rows.append({'name':n,'feedback':v.get('feedback'),'score':v.get('score')})
                                value=report(args['path'],rows)
                            source={'skill':step['skill'],'source_bindings':deepcopy(st.get('source_bindings',[]))}
                            if step['skill']=='native_action':self.r.resolve_action_output(root,bid,args['name'],value,source)
                            else:self.r.resolve_binding(fid,bid,value,source)
                            self.r.complete_task(fid);progress=True
                    except Exception as exc:
                        from agent.inference_safeguards import InferenceLimitError
                        if isinstance(exc,InferenceLimitError):
                            budget=self.state.get('budgets',{}).get(root)
                            if budget is not None:budget['remaining']+=1;budget['calls']-=1
                            error=redact(str(exc));st['phase']='failed';self.state['errors'].append({'frame':fid,'phase':'inference_limit','error':error})
                            self.state.setdefault('blocked',{})[root]={'reason':'inference limit','error':error}
                            for child in list(self.r.frames.values()):
                                if child.parent==root and child.status not in ('completed','cancelled','blocked'):self.r.cancel_task(child.id,'inference limit')
                            self.r.block_task(root,error)
                            steps+=1;break
                        error=redact(f'{type(exc).__name__}: {exc}')
                        action_definition=self.r.registry.actions.get((args or {}).get('name')) if step['skill']=='native_action' else None
                        if isinstance(exc,(TimeoutError,ConnectionError)) and action_definition and action_definition.execution_type in ('immutable_read','mutable_read','pure_computation') and st.get('safe_retries',0)<1:
                            st['safe_retries']=st.get('safe_retries',0)+1;self.state['errors'].append({'frame':fid,'phase':'safe_retry','error':error});progress=True;steps+=1;continue
                        self.state['errors'].append({'frame':fid,'error':error});st['phase']='failed'
                        partial=[]
                        if step['skill']=='collect_information':
                            for child in st.get('children',[]):
                                if self.r.frames[child['frame']].status=='completed':partial.append({'name':child['name'],'value':self.r.retrieve_binding(fid,child['binding']).value})
                                if self.r.frames[child['frame']].status not in ('completed','cancelled'):self.r.cancel_task(child['frame'],'collection failed')
                            if partial:
                                partial_id=bid+':partial';self.r.create_binding(fid,{'id':partial_id,'name':step['output']+' partial results','data_type':'list','visibility':'descendants'});self.r.resolve_binding(fid,partial_id,partial,{'skill':'collect_information','partial':True});self.r.export_binding(fid,partial_id,root)
                        action=(args or step['inputs']).get('name') if step['skill']=='native_action' else step['skill']
                        definition=self.r.registry.actions.get(action);classification=definition.execution_type if definition else 'unknown'
                        uncertain=step['skill'] in ('notify','request_information','collect_information') or (step['skill']=='native_action' and classification not in ('pure_computation','immutable_read','mutable_read'))
                        if isinstance(exc,ActionExecutionError) and exc.effect_status=='failed_before_effect':uncertain=False
                        if 'HTTP 401' in error or 'authorization_required' in error:category='authentication_error'
                        elif 'clarification limit' in error:category='clarification_exhausted';uncertain=False
                        elif isinstance(exc,(ValueError,TypeError)):category='invalid_or_missing_information'
                        else:category='external_failure' if step['skill'] in ('native_action','notify','request_information') else 'execution_failure'
                        outcome={'status':'recovery_required','frame':fid,'failed_action':action,'error_type':category,'error_details':error,'retryable':False,'uncertain_side_effect':uncertain,'partial_outputs':[bid+':partial'] if partial else [],'completed_outputs':[root+':'+s['output'] for s in plan['steps'] if root+':'+s['id'] in self.r.frames and self.r.frames[root+':'+s['id']].status=='completed'],'available_capabilities':sorted([a.name for a in self.r.registry.actions.values() if not a.reply_event_type])}
                        outcome['effect_status']='failed_before_effect' if isinstance(exc,ActionExecutionError) else 'unknown_effect' if uncertain else 'partial_effect' if partial else 'not_observed'
                        if isinstance(exc,ActionExecutionError):outcome['error_code']=exc.error_code
                        if action in ('list_documents','download_document','upload_document'):outcome['service']='owncloud'
                        if step['skill']=='native_action':outcome['argument_hash']=hashlib.sha256(json.dumps((args or step['inputs']).get('arguments'),sort_keys=True,default=str).encode()).hexdigest()
                        self.state.setdefault('outcomes',{}).setdefault(root,[]).append(outcome)
                        if self.r.frames[fid].status not in ('completed','cancelled'):self.r.cancel_task(fid,'skill failed')
                    steps+=1
                    if steps>=max_steps:break
                failed=[s for s in plan['steps'] if self.state['steps'].get(root+':'+s['id'],{}).get('phase')=='failed']
                if expired():return result(steps)
                running=[s for s in plan['steps'] if root+':'+s['id'] in self.r.frames and self.r.frames[root+':'+s['id']].status in ('active','waiting')]
                if failed and not running and root not in self.state.setdefault('blocked',{}):
                    outcomes=self.state.get('outcomes',{}).get(root,[])
                    repeated_auth=len(outcomes)>1 and outcomes[-1]['error_type']=='authentication_error' and outcomes[-2]['error_type']=='authentication_error' and (outcomes[-1].get('service') or outcomes[-1]['failed_action'])==(outcomes[-2].get('service') or outcomes[-2]['failed_action'])
                    if repeated_auth:
                        self.state['blocked'][root]={'reason':'authorization required after failed alternative','error':outcomes[-1]['error_details']};self.r.block_task(root,'authorization required after failed alternative')
                    elif self.replan_fn and self.state.get('selection',{}).get(root)=='model_generated':
                        previous=deepcopy(plan);completed=[s for s in plan['steps'] if root+':'+s['id'] in self.r.frames and self.r.frames[root+':'+s['id']].status=='completed']
                        self.state.setdefault('plan_history',{}).setdefault(root,[]).append(previous);self.state['plans'][root]={'steps':completed,'complete':False}
                        error=self.state['errors'][-1]['error']
                        for _ in range(2):
                            if expired():return result(steps)
                            try:
                                self._consume_inference(root);fragment=self.replan_fn(root,error);self.extend(root,fragment);progress=True;break
                            except Exception as exc:
                                from agent.inference_safeguards import InferenceLimitError
                                if isinstance(exc,InferenceLimitError):
                                    budget=self.state.get('budgets',{}).get(root)
                                    if budget is not None:budget['remaining']+=1;budget['calls']-=1
                                    self.state['blocked'][root]={'reason':'inference limit','error':str(exc)};self.r.block_task(root,str(exc));break
                                error=redact(f'{type(exc).__name__}: {exc}');self.state['errors'].append({'frame':root,'phase':'replan','error':error})
                        else:self.state['blocked'][root]={'reason':'replanning failed','error':error};self.r.block_task(root,'replanning failed')
                    else:self.state['blocked'][root]={'reason':'skill failure requires inspection','error':self.state['errors'][-1]['error']};self.r.block_task(root,'skill failure requires inspection')
                elif not failed and all(root+':'+s['id'] in self.r.frames and self.r.frames[root+':'+s['id']].status=='completed' for s in plan['steps']):
                    if plan.get('complete',True):
                        contract=self.state.get('completion_contracts',{}).get(root);error=None;checks=[]
                        if contract is not None:
                            from runtime.unified.completion_contract import validate_contract
                            try:validate_contract(self.r,root,contract)
                            except (ValueError,KeyError,PermissionError,TypeError) as exc:error=redact(f'{type(exc).__name__}: {exc}')
                            for item in ([{'outputs':[bid]} for bid in contract.get('outputs',[])]+[{'checks':[check]} for check in contract.get('checks',[])]):
                                try:validate_contract(self.r,root,item);checks.append({'requirement':deepcopy(item),'status':'satisfied'})
                                except (ValueError,KeyError,PermissionError,TypeError) as exc:
                                    invalid=isinstance(exc,ValueError) and ('unknown check' in str(exc) or 'invalid check' in str(exc))
                                    checks.append({'requirement':deepcopy(item),'status':'unverifiable' if invalid else 'unsatisfied','error':redact(f'{type(exc).__name__}: {exc}')})
                        status='unverified' if contract is None or not checks else 'satisfied' if error is None else 'partial' if any(x['status']=='satisfied' for x in checks) else 'unverifiable' if any(x['status']=='unverifiable' for x in checks) else 'unsatisfied'
                        self.state.setdefault('completion_assessments',{})[root]={'execution':'plan_steps_completed','structural':status,'checks':checks,'semantic':'unverified','error':error}
                        if error:
                            self.state['errors'].append({'frame':root,'phase':'completion_contract','error':error})
                            if self.replan_fn and self.state.get('selection',{}).get(root)=='model_generated':
                                for _ in range(2):
                                    if expired():return result(steps)
                                    try:self._consume_inference(root);fragment=self.replan_fn(root,'Completion requirement not satisfied: '+error);self.extend(root,fragment);progress=True;break
                                    except Exception as exc:
                                        from agent.inference_safeguards import InferenceLimitError
                                        if isinstance(exc,InferenceLimitError):
                                            budget=self.state.get('budgets',{}).get(root)
                                            if budget is not None:budget['remaining']+=1;budget['calls']-=1
                                            self.state['blocked'][root]={'reason':'inference limit','error':str(exc)};self.r.block_task(root,str(exc));break
                                        error=redact(f'{type(exc).__name__}: {exc}');self.state['errors'].append({'frame':root,'phase':'completion_replan','error':error})
                                else:self.state.setdefault('blocked',{})[root]={'reason':'completion requirements unmet','error':error};self.r.block_task(root,'completion requirements unmet')
                            else:self.state.setdefault('blocked',{})[root]={'reason':'completion requirements unmet','error':error};self.r.block_task(root,'completion requirements unmet')
                        else:
                            outputs=[root+':'+plan['steps'][-1]['output']];self.r.complete_task(root,outputs);progress=True
                    elif self.replan_fn and root not in self.state.setdefault('blocked',{}):
                        error=None
                        for _ in range(2):
                            if expired():return result(steps)
                            try:
                                self._consume_inference(root);fragment=self.replan_fn(root,error);self.extend(root,fragment);progress=True;break
                            except Exception as exc:
                                from agent.inference_safeguards import InferenceLimitError
                                if isinstance(exc,InferenceLimitError):
                                    budget=self.state.get('budgets',{}).get(root)
                                    if budget is not None:budget['remaining']+=1;budget['calls']-=1
                                    self.state['blocked'][root]={'reason':'inference limit','error':str(exc)};self.r.block_task(root,str(exc));break
                                error=redact(f'{type(exc).__name__}: {exc}');self.state['errors'].append({'frame':root,'phase':'replan','error':error})
                        else:self.state['blocked'][root]={'reason':'replanning failed','error':error};self.r.block_task(root,'replanning failed')
                    elif not self.replan_fn:
                        self.state.setdefault('blocked',{})[root]={'reason':'plan requires an extension but no planner is available'};self.r.block_task(root,'plan requires an extension but no planner is available')
            if not progress:break
        return result(steps)
