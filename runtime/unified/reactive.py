"""Flat reactive decision policy over the existing task runtime and event manager."""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import re
import uuid
from runtime.artifacts.views import binding_view
from runtime.unified.redaction import redact

# Re-export these established names for experimental adapters.
from runtime.unified.reactive_mapping import (
    POLICY, NATIVE_POLICY, native_tools, map_input, map_output, verify_references,
)
from runtime.unified.neural_mapping import NeuralRequest, ExposedReference


def submit(controller, goal, *, task_id=None, budget=30, constraints=None, inputs=None, session_headers='{}', allowed_people=None, completion_contract=None, conversational=False, semantic_verification=False, interface='json'):
    if interface not in ('json','native'):raise ValueError('invalid reactive interface')
    if type(budget) is not int or budget<1:raise ValueError('positive inference budget required')
    if not isinstance(session_headers,str) or not isinstance(json.loads(session_headers),dict):raise ValueError('authenticated session headers required')
    if allowed_people is not None and (not isinstance(allowed_people,list) or any(not isinstance(n,str) or not n for n in allowed_people)):raise ValueError('invalid contact authorization')
    if inputs is not None:
        if not isinstance(inputs,dict) or len(inputs)>32 or any(not isinstance(k,str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,63}',k) for k in inputs):raise ValueError('invalid inputs')
        encoded=json.dumps(inputs,allow_nan=False)
        if len(encoded.encode())>5_000_000 or json.loads(encoded)!=inputs:raise ValueError('inputs must be bounded, lossless JSON')
        if controller.runtime.store.artifact_store is None:raise ValueError('artifact store required for inputs')
    if completion_contract is not None and (not isinstance(completion_contract,dict) or set(completion_contract)-{'outputs','checks'} or not isinstance(completion_contract.get('outputs',[]),list) or not isinstance(completion_contract.get('checks',[]),list)):raise ValueError('invalid completion contract')
    if type(conversational) is not bool:raise ValueError('conversational must be boolean')
    if type(semantic_verification) is not bool:raise ValueError('semantic_verification must be boolean')
    if conversational and semantic_verification:raise ValueError('semantic verification is for terminal tasks, not continuing turns')
    r=controller.runtime;root=r.create_task(goal,constraints,task_id=task_id or 'reactive_'+uuid.uuid4().hex)
    for name,value in (inputs or {}).items():
        bid=root+':'+name;r.create_binding(root,{'id':bid,'name':name,'data_type':'json','visibility':'descendants'});r.resolve_binding(root,bid,value,{'source':'caller input'})
    r.agent_state.setdefault('__flat_reactive__',{})[root]={'remaining':budget,'calls':0,'history':[],'traces':[],'last_observation':None,'failures':[],'outputs':[],'completion_contract':deepcopy(completion_contract),'conversational':conversational,'semantic_verification':semantic_verification,'awaiting_user':False,'last_response':None,'interface':interface}
    controller._state().setdefault('skill_contacts',{})[root]={}
    controller._state().setdefault('skill_sessions',{})[root]={'headers':session_headers,'allowed_people':deepcopy(allowed_people)}
    return root


def run(controller,max_steps,deadline_at=None,snapshot_path=None):
    r=controller.runtime;steps=0
    deadline=datetime.fromisoformat(deadline_at.replace('Z','+00:00')) if deadline_at else None
    for root,state in list(r.agent_state.get('__flat_reactive__',{}).items()):
        while steps<max_steps and r.frames[root].status=='active':
            if state.get('awaiting_user'):break
            if deadline and datetime.now(timezone.utc)>=deadline:return {'steps':steps,'deadline_reached':True}
            if state['remaining']<=0:r.block_task(root,'inference budget exhausted');break
            # A routed event resumes the same root; include it once as evidence.
            events=[e for e in r.frames[root].history if e.get('kind')=='resumed']
            if events:
                oid=events[-1].get('data',{}).get('observation_id')
                if oid and oid!=state['last_observation']:
                    state['history'].append({'event':binding_view({'id':oid,'name':'external observation','type':'json','value':r.retrieve_observation(oid)},'full')});state['last_observation']=oid
            views=[];references=[]
            for b in r.find_bindings(root):
                if b.resolution=='resolved' and b.validity=='valid':
                    views.append(binding_view({'id':b.id,'name':b.name,'type':b.data_type,'value':b.value,'version':b.version,'provenance':b.provenance},'auto' if 'inspect_binding' in r.registry.actions else 'full',max_inline_bytes=32768))
                    references.append(ExposedReference(b.id,b.version,b.data_ref,b.artifact_ref))
            if state.get('pending_response') is not None:
                proposed=state.pop('pending_response');verify={'instruction':'Assess whether the proposed response and recorded evidence satisfy the original task. Do not invent evidence. Return JSON {"status":"satisfied|incomplete|unverifiable","reason":"..."}.','goal':r.frames[root].goal,'constraints':r.frames[root].constraints,'bindings':views,'history':state['history'],'proposed_response':proposed}
                state['remaining']-=1;state['calls']+=1;steps+=1;verification_trace={'purpose':'semantic_completion','prompt':redact(verify)}
                try:
                    assessment=controller.client.complete(json.dumps(verify,ensure_ascii=False,default=str));verification_trace.update(output=redact(assessment.text),usage={'input_tokens':assessment.input_tokens,'output_tokens':assessment.output_tokens,'reasoning_tokens':((assessment.raw or {}).get('usage',{}).get('output_tokens_details') or {}).get('reasoning_tokens')},latency_seconds=assessment.latency_seconds)
                    verdict=json.loads(assessment.text)
                    if not isinstance(verdict,dict) or verdict.get('status') not in ('satisfied','incomplete','unverifiable') or not isinstance(verdict.get('reason'),str):raise ValueError('invalid semantic completion assessment')
                    state['history'].append({'completion_assessment':deepcopy(verdict)})
                    if verdict['status']!='satisfied':raise ValueError('completion assessment '+verdict['status']+': '+verdict['reason'])
                    bid=root+':answer';r.create_binding(root,{'id':bid,'name':'answer','data_type':'str'});r.resolve_binding(root,bid,proposed,{'source':'model response','invocation_id':state.pop('pending_response_invocation',None)});r.complete_task(root,[bid]);state['outputs'].append(bid)
                except Exception as exc:
                    error=redact(f'{type(exc).__name__}: {exc}');verification_trace['error']=error;state['history'].append({'error':error});r._event(root,'reactive_error',{'error':error})
                    from agent.inference_safeguards import InferenceLimitError
                    if isinstance(exc,InferenceLimitError):
                        state['remaining']+=1;state['calls']-=1;r.block_task(root,error)
                finally:
                    state['traces'].append(verification_trace)
                    if snapshot_path:controller._after_step(snapshot_path)
                continue
            actions=[{'name':a.name,'inputs':a.inputs,'description':a.description,'execution_type':a.execution_type} for a in r.registry.actions.values()]
            request=NeuralRequest(r.frames[root].goal,{'constraints':r.frames[root].constraints,'bindings':views,'history':state['history'],'references':references},tuple(actions),'reactive-'+state.get('interface','json'))
            state['remaining']-=1;state['calls']+=1;steps+=1
            trace={'purpose':'reactive_action'}
            decision=None
            try:
                input_mapper=getattr(controller,'reactive_input_mapper',None) or map_input
                output_mapper=getattr(controller,'reactive_output_mapper',None) or map_output
                prompt,tool_contracts,mapping_context=input_mapper(request,'inference_'+uuid.uuid4().hex)
                trace['prompt']=redact(prompt)
                trace['invocation_id']=mapping_context.invocation_id
                trace['mapping_references']=redact([{'binding':ref.binding_id,'version':ref.version,'data_ref':ref.data_ref,'artifact_ref':ref.artifact_ref} for ref in mapping_context.references])
                from agent.inference_safeguards import GuardedClient
                # Legacy direct controllers may supply a plain completion client.
                invocation_kwargs={'invocation_id':mapping_context.invocation_id} if isinstance(controller.client,GuardedClient) else {}
                if tool_contracts is not None:
                    trace['tools']=redact(tool_contracts)
                    response=controller.client.complete_tools(json.dumps(prompt,ensure_ascii=False,default=str),tool_contracts,**invocation_kwargs)
                else:
                    response=controller.client.complete(json.dumps(prompt,ensure_ascii=False,default=str),**invocation_kwargs)
                trace.update(output=redact(response.text),usage={'input_tokens':response.input_tokens,'output_tokens':response.output_tokens,'reasoning_tokens':((response.raw or {}).get('usage',{}).get('output_tokens_details') or {}).get('reasoning_tokens')},latency_seconds=response.latency_seconds)
                if tool_contracts is not None:
                    calls=getattr(response,'tool_calls',None) or []
                    trace['tool_calls']=redact([{'id':c.get('id'),'name':c.get('name')} for c in calls])
                decision=output_mapper(response,mapping_context)
                if tool_contracts is not None and trace['tool_calls'] and isinstance(decision,dict) and decision.get('kind')=='tool':
                    trace['tool_calls'][0]['arguments']=redact(decision.get('arguments'))
                if not isinstance(decision,dict):raise ValueError('decision must be an object')
                if decision.get('kind')!='tool':state.pop('repeated_failure',None)
                if decision.get('kind')=='respond':
                    if set(decision)!={'kind','text'} or not isinstance(decision['text'],str):raise ValueError('response requires text')
                    if state.get('completion_contract') is not None:
                        from runtime.unified.completion_contract import validate_contract
                        validate_contract(r,root,state['completion_contract'])
                    if state.get('conversational'):
                        state['last_response']=decision['text'];state['awaiting_user']=True;state['history'].append({'assistant_message':decision['text']})
                    elif state.get('semantic_verification'):
                        state['pending_response']=decision['text'];state['pending_response_invocation']=mapping_context.invocation_id
                    else:
                        bid=root+':answer';r.create_binding(root,{'id':bid,'name':'answer','data_type':'str'});r.resolve_binding(root,bid,decision['text'],{'source':'model response','invocation_id':mapping_context.invocation_id});r.complete_task(root,[bid]);state['outputs'].append(bid)
                elif decision.get('kind')=='tool':
                    if set(decision)!={'kind','name','arguments'} or not isinstance(decision['name'],str) or not isinstance(decision['arguments'],dict):
                        state.pop('repeated_failure',None);raise ValueError('tool decision requires name and arguments')
                    action=r.registry.actions.get(decision['name'])
                    if action is None:
                        state.pop('repeated_failure',None);raise ValueError('unknown registered action')
                    signature=hashlib.sha256(json.dumps(decision['arguments'],sort_keys=True,default=str).encode()).hexdigest()
                    if any(x['name']==action.name and x['signature']==signature for x in state['failures']):
                        marker=action.name+':'+signature;prior=state.get('repeated_failure',{})
                        count=prior.get('count',0)+1 if prior.get('marker')==marker else 1
                        state['repeated_failure']={'marker':marker,'count':count}
                        if count>=2:r.block_task(root,'repeated identical failed action decisions')
                        if action.execution_type=='pure_computation':raise ValueError('repeated failed deterministic action was not executed; correct its arguments using the earlier error')
                        raise ValueError('identical failed action was not repeated; reconcile any possible effects or change the authorized action')
                    state.pop('repeated_failure',None)
                    controller._activate(root)
                    bid=root+':action_'+str(state['calls']);r.create_binding(root,{'id':bid,'name':'Result of '+action.name,'data_type':action.output_type})
                    try:
                        from runtime.unified.information import _lock
                        with _lock(r):
                            verify_references(decision,mapping_context,r,root)
                            result=r.execute_action(root,action.name,decision['arguments'],bid,idempotency_key=root+':reactive:'+str(state['calls']))
                    except Exception:
                        state['failures'].append({'name':action.name,'signature':signature});raise
                    state['outputs'].append(bid)
                    state['history'].append({'action':action.name,'arguments':deepcopy(decision['arguments']),'result':binding_view({'id':bid,'name':'Result of '+action.name,'type':action.output_type,'value':result},'auto' if 'inspect_binding' in r.registry.actions else 'full',max_inline_bytes=32768)})
                    if action.reply_event_type:
                        if not isinstance(result,dict) or not isinstance(result.get(action.reply_id_field),str):raise ValueError('asynchronous action missing correlation')
                        controller.app.manager.subscribe(root+':reactive_wait:'+str(state['calls']),root,action.reply_event_type,{'correlation_id':result[action.reply_id_field]},None)
                else:raise ValueError('unknown decision kind')
            except Exception as exc:
                if not isinstance(decision,dict):state.pop('repeated_failure',None)
                error=redact(f'{type(exc).__name__}: {exc}');trace['error']=error;state['history'].append({'error':error});r._event(root,'reactive_error',{'error':error})
                from agent.inference_safeguards import InferenceLimitError
                if isinstance(exc,InferenceLimitError):
                    state['remaining']+=1;state['calls']-=1;r.block_task(root,error)
            finally:
                state['traces'].append(trace)
                if snapshot_path:controller._after_step(snapshot_path)
    return {'steps':steps,'deadline_reached':False}
