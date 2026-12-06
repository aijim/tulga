"""Experimental model-directed AppWorld runner using synchronous control scopes.

No task-specific procedure, evaluator data or generated Python is supplied to the
model. A foreach body is a model-driven subtask; carry is ordinary task state.
"""
import json, os, socket, sys, time, uuid
from pathlib import Path
from appworld import AppWorld
from adapters.appworld.backend import AppWorldBackend
from agent.model_client import OpenAIResponsesClient, OpenAICompatibleClient
from experiments.controlled_recording import BudgetLedger, InferenceRecorder, _atomic_json, BudgetExceeded
from runtime.unified import Action, ActionRegistry, ControlExecutor, TaskRuntime
from runtime.unified.redaction import redact
from experiments.scoped_control_helpers import authorize_action, visible_capabilities, local_finish, local_inputs, capture_scope_trace, hydrate

class Stop(BaseException): pass

def main():
    task, outname = sys.argv[1:]
    root = Path(outname)
    root.mkdir(parents=True, exist_ok=False, mode=0o700)
    ledger = BudgetLedger(root/'ledger.json', 3, 3, task+':scoped')
    recorder = InferenceRecorder(root/'inferences.json', ledger, task, 'scoped')
    provider = os.environ.get('TULGA_SCOPED_PROVIDER', 'openai')
    if provider == 'gemini':
        model = 'gemini-3.5-flash-lite'
        client = OpenAICompatibleClient('https://generativelanguage.googleapis.com/v1beta/openai/', model, os.environ['GEMINI_API_KEY'], timeout=120)
        real_create = client._client.chat.completions.create
        def limited(**kwargs):
            kwargs['max_tokens'] = 2048
            kwargs['response_format'] = {'type': 'json_object'}
            return real_create(**kwargs)
        client._client.chat.completions.create = limited
    elif provider == 'openai':
        model = os.environ.get('TULGA_SCOPED_MODEL', 'gpt-4.1-mini')
        if model not in ('gpt-4.1-mini', 'gpt-5.6-luna'):
            raise ValueError('unsupported model for this guarded run')
        client = OpenAIResponsesClient('https://api.openai.com/v1', model, os.environ['OPENAI_API_KEY'], timeout=120)
        real_create = client._client.responses.create
        def limited(**kwargs):
            kwargs['max_output_tokens'] = 2048
            kwargs['service_tier'] = 'default'
            return real_create(**kwargs)
        client._client.responses.create = limited
    else:
        raise ValueError('unknown provider')
    record = {'task': task, 'provider': provider, 'model': model, 'model_call_limit': 30, 'world_interaction_limit': 60,
              'budget_reservation_usd': 3, 'method': 'model-directed foreach with goal-driven scoped bodies',
              'official_evaluation': None, 'model_calls': 0}
    started = time.monotonic(); runtime = None
    try:
        with AppWorld(task_id=task, experiment_name='tulga-scoped-'+uuid.uuid4().hex, max_interactions=60) as world:
            backend = AppWorldBackend(world)
            registry = ActionRegistry()
            def wrap(name):
                def execute(arguments_json):
                    result = backend.execute(name, {'arguments_json': arguments_json}, uuid.uuid4().hex)
                    if result['status'] != 'completed': raise RuntimeError(result.get('error', 'API execution failed'))
                    raw = result['value']['output']
                    try: return json.loads(raw)
                    except ValueError: return {'raw_output': raw}
                return execute
            for name in backend.docs:
                registry.register(Action(name, wrap(name), {'arguments_json': 'str'}, 'json', kind='external'))
            runtime = TaskRuntime(registry); runtime.create_task(world.task.instruction, task_id='task')
            capabilities = [{'name': n, 'description': d['description']} for n,d in backend.docs.items()]
            decisions = []; context_by_frame = {}; call_index = [0]
            def checkpoint():
                _atomic_json(root/'snapshot.json', redact(runtime.snapshot())); os.chmod(root/'snapshot.json', 0o600)
            def model_call(frame, goal, inputs, history, is_parent):
                if record['model_calls'] >= 30: raise Stop('model decision limit reached')
                prompt = {'objective': goal,
                  'rules': ('Use authorized documented APIs only. ' + ('Call supervisor__complete_task before finishing the root task. ' if is_parent else 'Finish the local goal without submitting the root task. ') + 'Never invent observations. Return one JSON decision per call. Request action schemas with describe before invoking them. API arguments are objects matching schemas. Use {"$binding":"ID","path":["field",0]} for previous results. Combine lists with {"$concat":[list-or-reference,...]}.'),
                  'decisions': {'action': {'kind':'action','name':'documented API name','arguments':'object'},
                    'describe': {'kind':'describe','names':['documented API names']},
                    'finish': {'kind':'finish','result':'any JSON value'},
                    **({'foreach': {'kind':'foreach','collection':{'$binding':'ID','path':[]},'goal':'per-item objective','inputs':'object of extra explicit inputs'}} if is_parent else {})},
                  'control': 'A foreach processes the collection in order using a separate goal-driven scope per item. The host passes a trace of the previous completed scope as experience. Parent may finish only after supervisor completion.' if is_parent else 'Process only the current item and finish the local scope when its objective is satisfied. Previous experience is an example: use the current item and current observations for all item-specific values.',
                  'inputs': inputs if is_parent else local_inputs(runtime, frame, inputs), 'history': history, 'available_actions': visible_capabilities(runtime, frame, capabilities)}
                if is_parent: prompt['task'] = world.task.instruction
                raw = json.dumps(prompt, ensure_ascii=False)
                req={'model':model,'prompt':raw,'max_output_tokens':2048,'service_tier':'default'}
                try: item, t = recorder.start(model,'agent_decision',req,2048,None)
                except BudgetExceeded as exc: raise Stop('budget reservation limit') from exc
                record['model_calls'] += 1
                try:
                    response = client.complete(raw)
                    recorder.finish(item,t,{'text':response.text,'usage':(response.raw or {}).get('usage'),'provider_response':response.raw})
                except Exception as exc:
                    recorder.finish(item,t,error=exc); raise Stop('provider error: '+type(exc).__name__) from exc
                text=response.text.strip()
                if text.startswith('```'): text=text.split('\n',1)[1].rsplit('```',1)[0]
                try:
                    return json.loads(text)
                except json.JSONDecodeError:
                    decoder=json.JSONDecoder(); decision,end=decoder.raw_decode(text)
                    remaining=text[end:].strip()
                    # Only the first decision is executed; subsequent proposed
                    # decisions did not observe the result and are discarded.
                    while remaining:
                        _,end=decoder.raw_decode(remaining)
                        remaining=remaining[end:].strip()
                    return decision
            def loop(frame, goal, inputs, parent=False):
                history=[]; values={}; context_by_frame[frame]=history
                while True:
                    decision=model_call(frame,goal,inputs,history,parent)
                    try:
                        if isinstance(decision,dict) and 'kind' not in decision and len(decision)==1:
                            key, value = next(iter(decision.items()))
                            if key in ('describe','action','foreach','finish') and isinstance(value,dict):
                                decision={'kind':key,**value}
                        kind=decision.get('kind')
                        if kind == 'describe':
                            names=decision['names']
                            if not isinstance(names,list) or not names or len(names)>20: raise ValueError('describe requires up to 20 names')
                            for name in names: authorize_action(runtime, frame, name)
                            schemas=[{'name':n,**backend.docs[n]} for n in names]
                            history.append({'decision':decision,'schemas':schemas})
                        elif kind == 'action':
                            name=decision['name']; authorize_action(runtime, frame, name)
                            args=hydrate(decision['arguments'],values)
                            if not isinstance(args,dict): raise ValueError('action arguments must be an object')
                            call_index[0]+=1; bid=frame+':action:'+str(call_index[0])
                            runtime.create_binding(frame,{'id':bid,'name':name,'data_type':'json'})
                            value=runtime.execute_action(frame,name,{'arguments_json':json.dumps(args,ensure_ascii=False)},output_binding=bid,idempotency_key=bid)
                            alias='b'+str(len(values));values[alias]=value
                            history.append({'decision':decision,'result_binding':alias,'result':value})
                        elif kind == 'foreach' and parent:
                            collection=hydrate(decision['collection'],values)
                            if not isinstance(collection,list): raise ValueError('collection must be a list')
                            extra=hydrate(decision.get('inputs',{}),values)
                            spec={'control':'foreach','collection':collection,'on_failure':'collect',
                                'carry':{'initial':None,'from_output':'experience'},
                                'body':{'control':'subtask','goal':decision['goal'],'outputs':['result','experience']}}
                            result_id=control.execute(frame,spec,extra)
                            value=runtime.retrieve_binding(frame,result_id).value
                            alias='b'+str(len(values));values[alias]=value
                            history.append({'decision':decision,'result_binding':alias,'result':value})
                        elif kind == 'finish':
                            if parent and not world.task_completed(): raise ValueError('call supervisor__complete_task before finishing')
                            if parent: return {'result': decision.get('result')}
                            result=local_finish(decision)
                            history.append({'decision': {'kind': 'finish', 'result': result['result']}})
                            return result
                        else: raise ValueError('invalid decision kind')
                    except Exception as exc:
                        history.append({'decision':decision,'error':f'{type(exc).__name__}: {exc}'})
                    finally:
                        checkpoint()
            def goal_runner(frame, goal, inputs):
                try:
                    result = loop(frame,goal,inputs)
                except BaseException:
                    capture_scope_trace(runtime, frame, context_by_frame.get(frame, []))
                    checkpoint()
                    raise
                result['experience'] = capture_scope_trace(runtime, frame, context_by_frame[frame])
                return result
            control=ControlExecutor(runtime,goal_runner)
            try:
                loop('task',world.task.instruction,{},True)
                record['status']='finished'
            except Stop as exc:
                record['status']='stopped';record['reason']=str(exc)
            record['world_completed']=world.task_completed();record['world_interactions']=world.num_interactions
            record['foreach_invocations']=sum(1 for f in runtime.frames.values() if f.goal == 'foreach')
            checkpoint()
            client._client.close(); keys={name:os.environ.pop(name,None) for name in ('OPENAI_API_KEY','GEMINI_API_KEY')};original=socket.socket.connect;blocked=[]
            try:
                def guard(sock,address):
                    if sock.family in (socket.AF_INET,socket.AF_INET6):blocked.append(True);raise OSError('evaluation network disabled')
                    return original(sock,address)
                socket.socket.connect=guard
                result=world.evaluate().to_dict()
                if blocked:raise RuntimeError('evaluator attempted network access')
                record['official_evaluation']=result
            finally:
                socket.socket.connect=original
                for name,key in keys.items():
                    if key is not None:os.environ[name]=key
    except Exception as exc:
        record.update(status='error',error=redact(f'{type(exc).__name__}: {exc}'))
    finally:
        record['elapsed_seconds']=time.monotonic()-started
        record['reserved_usd']=sum(float(x['reserved_usd']) for x in ledger.entries)
        _atomic_json(root/'result.json',redact(record));os.chmod(root/'result.json',0o600)
    print(json.dumps({k:v for k,v in record.items() if k!='official_evaluation'}), flush=True)
    print('official success:', (record['official_evaluation'] or {}).get('success'),flush=True)

if __name__ == '__main__':main()
