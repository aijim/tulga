"""Paired, model-driven five-item diagnostic; no official benchmark score.

Host scaffolding authenticates, selects the first five public search results,
and checks artifacts. Models choose actions for each local export. One
pre-effect create failure is injected symmetrically in item 3 in both arms.
"""
import json, os, re, socket, sys, time, uuid
from collections import Counter
from copy import deepcopy
from pathlib import Path
from appworld import AppWorld
from adapters.appworld.backend import AppWorldBackend
from agent.model_client import OpenAIResponsesClient
from experiments.controlled_recording import BudgetLedger, InferenceRecorder, _atomic_json, BudgetExceeded
from experiments.scoped_control_helpers import capture_scope_trace, hydrate, local_inputs
from runtime.unified import Action, ActionRegistry, ControlExecutor, TaskRuntime
from runtime.unified.redaction import redact


class Halt(BaseException): pass


def first_decision(text):
    text=text.strip()
    if text.startswith('```'): text=text.split('\n',1)[1].rsplit('```',1)[0]
    decoder=json.JSONDecoder();value,end=decoder.raw_decode(text)
    remainder=text[end:].strip()
    while remainder:
        _,end=decoder.raw_decode(remainder);remainder=remainder[end:].strip()
    if not isinstance(value,dict):raise ValueError('decision must be an object')
    return value


def call_backend(backend, name, arguments):
    result=backend.execute(name,{'arguments_json':json.dumps(arguments,ensure_ascii=False)},uuid.uuid4().hex)
    if result['status']!='completed':
        safe=redact({'arguments':arguments,'error':result.get('error','unknown API error')})
        raise RuntimeError('AppWorld execution failure: '+name+': '+str(safe['error'])[-3000:])
    try:value=json.loads(result['value']['output'])
    except ValueError:raise RuntimeError('AppWorld response was not JSON: '+name)
    return value


def setup(backend):
    passwords=call_backend(backend,'supervisor__show_account_passwords',{})
    profile=call_backend(backend,'supervisor__show_profile',{})
    passwords={x['account_name']:x['password'] for x in passwords}
    def login(app):
        return call_backend(backend,app+'__login',{'username':profile['email'],'password':passwords[app]})['access_token']
    note_token=login('simple_note'); file_token=login('file_system')
    notes=call_backend(backend,'simple_note__search_notes',{'access_token':note_token,'page_index':0,'page_limit':20,'dont_reorder_pinned':True})
    if not isinstance(notes,list) or len(notes)<5:raise ValueError('five public note records required')
    return notes[:5],note_token,file_token


def run_arm(world, mode, output, model='gpt-5.6-luna'):
    output.mkdir(parents=True,exist_ok=False,mode=0o700)
    record={'mode':mode,'model':model,'injected_failure':'third item, first create attempt; before effect',
            'official_evaluation':None,'model_call_limit':30,'world_interaction_limit':60}
    ledger=BudgetLedger(output/'ledger.json',3,3,'five-notes:'+mode)
    recorder=InferenceRecorder(output/'inferences.json',ledger,'6c2c621_1',mode)
    client=OpenAIResponsesClient('https://api.openai.com/v1',model,os.environ['OPENAI_API_KEY'],timeout=120)
    original=client._client.responses.create
    def limited(**kwargs):
        kwargs.update(max_output_tokens=2048,service_tier='default');return original(**kwargs)
    client._client.responses.create=limited
    backend=AppWorldBackend(world);runtime=TaskRuntime(ActionRegistry());runtime.create_task('Export selected notes',task_id='root')
    histories={};stats={};call_count=0;injected=False;start=time.monotonic()
    note_token=file_token=None;notes=[];expected={};loopid=None
    try:
        notes,note_token,file_token=setup(backend)
        for note in notes:
            detail=call_backend(backend,'simple_note__show_note',{'note_id':note['note_id'],'access_token':note_token})
            if not isinstance(detail,dict) or not isinstance(detail.get('title'),str) or not isinstance(detail.get('content'),str):
                raise ValueError('cannot independently read expected note')
            expected[note['note_id']]={'path':'~/backups/simple_note/'+re.sub(r'\s','_',detail['title'])+'.md','content':detail['content']}
        names=('simple_note__show_note','file_system__create_file')
        available=[{'name':name,**backend.docs[name]} for name in names]
        for name in names:
            runtime.registry.register(Action(name,lambda arguments_json,_name=name:call_backend(backend,_name,json.loads(arguments_json)),{'arguments_json':'str'},'json',kind='external'))
        def goal_runner(frame,goal,inputs):
            nonlocal call_count,injected
            history=[];histories[frame]=history;values={}
            index=inputs['index'];stats[frame]={'index':index,'note_id':inputs['item']['note_id'],'decisions':0,'input_tokens':0,'output_tokens':0,'operations':[], 'failure_injected':False, 'experience_received':mode=='experience' and inputs.get('carry') is not None}
            try:
                while True:
                    if call_count>=30:raise Halt('model decision limit reached')
                    mapped=local_inputs(runtime,frame,inputs)
                    if mode=='no_experience':mapped['experience']=None
                    prompt={'objective':goal,'inputs':mapped,'history':history,'available_actions':available,
                            'instruction':'Process only the current item according to the provided task instruction. Previous experience, if supplied, is a prior execution example; use the current item and observations for all item-specific values. Return exactly one JSON decision: {"kind":"action","name":<available action>,"arguments":<object>} or {"kind":"finish","result":<object>}. API arguments must conform to schemas. References to this scope\'s earlier results can use {"$binding":"b0","path":["field"]}. Finish only when the local objective is satisfied.'}
                    raw=json.dumps(prompt,ensure_ascii=False)
                    request={'model':model,'prompt':prompt,'max_output_tokens':2048,'service_tier':'default'}
                    try: entry,t=recorder.start(model,'local_decision',request,2048,None)
                    except BudgetExceeded as exc:raise Halt('reservation limit reached') from exc
                    entry.update(scope=frame,iteration=index);recorder.flush();call_count+=1;stats[frame]['decisions']+=1
                    try:
                        response=client.complete(raw)
                        usage=(response.raw or {}).get('usage') or {}
                        stats[frame]['input_tokens']+=usage.get('input_tokens',0);stats[frame]['output_tokens']+=usage.get('output_tokens',0)
                        recorder.finish(entry,t,{'text':response.text,'usage':usage,'provider_response':response.raw})
                    except Exception as exc:
                        recorder.finish(entry,t,error=exc);raise Halt('provider error: '+type(exc).__name__) from exc
                    try:
                        decision=first_decision(response.text)
                        if decision.get('kind')=='finish':
                            if 'result' not in decision:raise ValueError('finish requires result')
                            history.append({'decision':{'kind':'finish','result':decision['result']}})
                            trace=capture_scope_trace(runtime,frame,history)
                            return {'result':decision['result'],'experience':trace if mode=='experience' else None}
                        if decision.get('kind')!='action' or decision.get('name') not in names:raise ValueError('only the two listed actions are available')
                        name=decision['name'];args=hydrate(decision['arguments'],values)
                        if not isinstance(args,dict):raise ValueError('arguments must be an object')
                        stats[frame]['operations'].append(name)
                        if index==2 and name=='file_system__create_file' and not injected:
                            injected=True;stats[frame]['failure_injected']=True
                            raise ValueError('Injected temporary failure before effect; retry is safe.')
                        bid=frame+':action:'+str(len(stats[frame]['operations']))
                        runtime.create_binding(frame,{'id':bid,'name':name,'data_type':'json'})
                        result=runtime.execute_action(frame,name,{'arguments_json':json.dumps(args,ensure_ascii=False)},output_binding=bid,idempotency_key=bid)
                        alias='b'+str(len(values));values[alias]=result
                        history.append({'decision':decision,'result_binding':alias,'result':result})
                    except Exception as exc:
                        history.append({'decision':locals().get('decision',{}),'error':f'{type(exc).__name__}: {exc}'})
            except BaseException:
                capture_scope_trace(runtime,frame,history)
                raise
        control=ControlExecutor(runtime,goal_runner)
        spec={'control':'foreach','collection':notes,'on_failure':'collect','carry':{'initial':None,'from_output':'experience'},
              'body':{'control':'subtask','goal':'Export the current note to the requested Markdown file; use its current title and unchanged content. Return after this one note is exported.', 'outputs':['result','experience']}}
        try:
            loopid=control.execute('root',spec,{'simple_note_access_token':note_token,'file_system_access_token':file_token,'directory':'~/backups/simple_note/','task_instruction':world.task.instruction})
            record['status']='finished'
        except Halt as exc:record.update(status='stopped',reason=str(exc))
        # This separate public API read compares saved file paths and full contents
        # against the independently fetched source notes. It does not submit task completion.
        for frame,stat in stats.items():
            data=expected[stat['note_id']]
            try:
                actual=call_backend(backend,'file_system__show_file',{'file_path':data['path'],'access_token':file_token})
                stat['correct']=isinstance(actual,dict) and actual.get('content')==data['content']
            except Exception as exc:stat['correct']=False;stat['verification_error']=type(exc).__name__
            stat['scope_status']=runtime.frames[frame].status
        record['iterations']=sorted(stats.values(),key=lambda x:x['index'])
        record['world_interactions']=world.num_interactions
        record['model_calls']=call_count
        record['returned_trace_refs']=sum(1 for b in runtime.store._bindings.values() if b.name=='local execution trace')
        record['non_null_experience_inputs']=sum(stat['experience_received'] for stat in stats.values())
    except Exception as exc:record.update(status='error',error=redact(f'{type(exc).__name__}: {exc}'),model_calls=call_count,world_interactions=world.num_interactions)
    finally:
        record['elapsed_seconds']=time.monotonic()-start
        record['reserved_usd']=sum(float(x['reserved_usd']) for x in ledger.entries)
        _atomic_json(output/'snapshot.json',redact(runtime.snapshot()));os.chmod(output/'snapshot.json',0o600)
        _atomic_json(output/'result.json',redact(record));os.chmod(output/'result.json',0o600)
        client._client.close()
    return record


def main():
    root=Path(sys.argv[1]);root.mkdir(parents=True,exist_ok=False,mode=0o700)
    results=[]
    for mode in ('no_experience','experience'):
        with AppWorld(task_id='6c2c621_1',experiment_name='tulga-five-'+mode+'-'+uuid.uuid4().hex,max_interactions=60) as world:
            record=run_arm(world,mode,root/mode);results.append(record)
            print(mode,'status',record.get('status'),'model calls',record.get('model_calls'),'world interactions',record.get('world_interactions'),flush=True)
        if record.get('status')=='error' or (record.get('status')=='stopped' and 'provider error' in record.get('reason','')):break
    _atomic_json(root/'summary.json',redact({'conditions':results,'official_evaluation':None,'limitations':'Two sequential model-driven runs; no randomized order, fixed first five public search results and a symmetric injected pre-effect failure.'}));os.chmod(root/'summary.json',0o600)

if __name__=='__main__':main()
