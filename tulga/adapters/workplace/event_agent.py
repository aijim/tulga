"""Workplace-specific contact and service composition for the execution host."""
from copy import deepcopy
import json, uuid
from tulga.runtime.unified import Action
from tulga.runtime.unified.execution_host import ExecutionHost, _serialized

class WorkplaceEventAgent(ExecutionHost):
 _event_source='workplace'
 _execution_prefix='workplace_'
 _state_key='__workplace_events__'
 def _register(self):
  super()._register()
  if 'service_request' in self.runtime.registry.actions:
   self.runtime.registry.register(Action('discover_contacts',self._discover_contacts,{'names':'list'},'dict',kind='external',description='Find uniquely named workplace users and prepare direct-message contacts for later information requests.'))
   if 'request_reply' in self.runtime.registry.actions:
    self.runtime.registry.register(Action('request_information',self._request_information,{'recipient':'str','question':'str'},'dict',kind='external',description='Ask a previously discovered contact for information and await their reply.',reply_event_type='tool_result',async_requires_intention=True))
    self.runtime.registry.register(Action('notify_contact',self._notify_contact,{'recipient':'str','text':'str'},'dict',kind='external',description='Send a message to a previously discovered contact without awaiting a reply.'))
 def validate_task_context(self,context):
  context=context or {};headers=context.get('session_headers','{}');allowed=context.get('allowed_people')
  if not isinstance(headers,str) or not isinstance(json.loads(headers),dict):raise ValueError('authenticated session headers required')
  if allowed is not None and (not isinstance(allowed,list) or any(not isinstance(n,str) or not n for n in allowed)):raise ValueError('invalid contact authorization')
 def prepare_reactive_task(self,root,context):
  context=context or {}
  self._state().setdefault('skill_contacts',{})[root]={}
  self._state().setdefault('skill_sessions',{})[root]={'headers':context.get('session_headers','{}'),'allowed_people':deepcopy(context.get('allowed_people'))}
 def _skill_catalog(self):
  from tulga.runtime.unified.skills import SKILLS
  return SKILLS
 def _skill_hooks(self):
  from tulga.workflows.meeting_feedback import generate_feedback_artifact
  return {'send_fn':self._skill_send,'notify_fn':self._skill_notify,'artifact_fn':generate_feedback_artifact,'failure_domain_fn':self._failure_domain}
 def _failure_domain(self,name):
  return 'owncloud' if name in ('list_documents','download_document','upload_document') else None
 def _check_pending(self,name,args):
  if {'room_id','sender'}<=set(args) and any(p.get('status')=='waiting' and p.get('arguments',{}).get('room_id')==args['room_id'] and p.get('arguments',{}).get('sender')==args['sender'] for p in self._state()['pending'].values()):raise ValueError('a reply from this sender and room is already pending; correlation would be ambiguous')
 def _skill_contracts(self):
  readiness=self.backend.capability_readiness() if hasattr(self.backend,'capability_readiness') else {}
  return [{**a,**({'availability':readiness.get('owncloud',{'status':'unknown'})} if a['name'] in ('list_documents','download_document','upload_document') else {})} for a in super()._skill_contracts()]
 @_serialized
 def submit_autonomous_task(self,instruction,session_headers='{}',task_id=None,budget=30,constraints=None,allowed_people=None,completion_contract=None,initial_bindings=None,application_context=None):
  if application_context is not None:
   session_headers=application_context.get('session_headers','{}');allowed_people=application_context.get('allowed_people')
  self.validate_task_context({'session_headers':session_headers,'allowed_people':allowed_people})
  root=super().submit_autonomous_task(instruction,task_id=task_id,budget=budget,constraints=constraints,completion_contract=completion_contract,initial_bindings=initial_bindings)
  self._state().setdefault('skill_contacts',{})[root]={}
  self._state().setdefault('skill_sessions',{})[root]={'headers':session_headers,'allowed_people':deepcopy(allowed_people)}
  return root
 def inspect(self):return {'runtime':self.app.inspect(),'workplace':deepcopy(self._state())}
 def _skill_send(self,frame,recipient,question,key):
  roots=[x for x in [frame]+self.runtime.ancestors(frame) if x in self._state().get('skill_contacts',{})]
  if len(roots)!=1:raise ValueError('skill root not found')
  contacts=self._state().get('skill_contacts',{}).get(roots[0],{})
  contact=contacts.get(recipient)
  if not isinstance(contact,dict):raise ValueError('recipient is not authorized for this skill')
  self._activate(frame)
  text=contact.get('question',question) if key.endswith(':request:1') else question
  args={'room_id':contact['room_id'],'sender':contact['sender'],'headers':contact['headers'],'text':text.replace('{recipient}',recipient)}
  result=self.runtime.execute_action(frame,'request_reply',args,idempotency_key=key)
  return {'message_id':result['message_id'],'reply_event_type':'tool_result'}
 def _request_information(self,recipient,question):
  if not self.active_frame:raise ValueError('active frame required')
  return self._skill_send(self.active_frame,recipient,question,self.active_frame+':request:'+uuid.uuid4().hex)
 def _notify_contact(self,recipient,text):
  if not self.active_frame:raise ValueError('active frame required')
  return self._skill_notify(self.active_frame,recipient,text,self.active_frame+':notify:'+uuid.uuid4().hex)
 def _skill_notify(self,frame,recipient,text,key):
  roots=[x for x in [frame]+self.runtime.ancestors(frame) if x in self._state().get('skill_contacts',{})]
  if len(roots)!=1:raise ValueError('skill root not found')
  contact=self._state().get('skill_contacts',{}).get(roots[0],{}).get(recipient)
  if not isinstance(contact,dict):raise ValueError('recipient is not authorized for this skill')
  headers=json.loads(contact['headers']);headers['Content-Type']='application/json'
  args={'url':'http://the-agent-company.com:3000/api/v1/chat.postMessage','method':'POST',
        'headers':json.dumps(headers),'body':json.dumps({'roomId':contact['room_id'],'text':text})}
  self._activate(frame);result=self.runtime.execute_action(frame,'service_request',args,idempotency_key=key)
  value=result.get('value') or {}
  try:body=json.loads(value.get('body',''))
  except (ValueError,TypeError):raise ValueError('invalid notification response')
  if value.get('status_code')!=200 or not body.get('success'):raise ValueError('notification rejected')
  return {'message_id':body.get('message',{}).get('_id'),'status':'sent'}
 def _discover_contacts(self,names):
  from urllib.parse import urlencode
  frame=self.active_frame
  if not frame or not isinstance(names,list) or not names or len(names)>50 or any(not isinstance(n,str) or not n for n in names) or len(set(names))!=len(names):raise ValueError('unique contact names required')
  roots=[x for x in [frame]+self.runtime.ancestors(frame) if x in self._state().get('skill_sessions',{})]
  if len(roots)!=1:raise ValueError('skill root not found')
  root=roots[0];session=self._state().get('skill_sessions',{}).get(root)
  if not session:raise PermissionError('workplace session unavailable')
  allowed=session.get('allowed_people')
  if allowed is not None and not set(names)<=set(allowed):raise PermissionError('contact outside authorized scope')
  headers=json.loads(session['headers']);headers['Content-Type']='application/json'
  def request(path,method,body,key):
   args={'url':'http://the-agent-company.com:3000/api/v1/'+path,'method':method,'headers':json.dumps(headers),'body':json.dumps(body) if body is not None else ''}
   result=self.runtime.execute_action(frame,'service_request',args,idempotency_key=key);value=result.get('value') or {}
   try:payload=json.loads(value.get('body',''))
   except (ValueError,TypeError):raise ValueError('invalid workplace discovery response')
   if value.get('status_code')!=200 or payload.get('success') is False:raise ValueError('workplace contact discovery failed')
   return payload
  query=urlencode({'query':json.dumps({'name':{'$in':names}}),'fields':json.dumps({'_id':1,'name':1,'username':1,'active':1})})
  users=request('users.list?'+query,'GET',None,frame+':users')['users'];selected={}
  for name in names:
   found=[u for u in users if u.get('name')==name and u.get('active') is not False]
   if len(found)!=1:raise ValueError('contact name is missing or ambiguous')
   selected[name]=found[0]
  contacts={}
  for index,name in enumerate(names):
   user=selected[name];room=request('im.create','POST',{'username':user['username']},frame+':room:'+str(index))['room']
   contacts[name]={'room_id':room.get('rid') or room['_id'],'sender':user['_id'],'headers':session['headers']}
  self._state().setdefault('skill_contacts',{}).setdefault(root,{}).update(contacts)
  return {'contacts':names,'count':len(names)}
 @_serialized
 def submit_reactive_task(self,instruction,session_headers,task_id=None,budget=30,constraints=None,allowed_people=None):
  if not isinstance(session_headers,str) or not isinstance(json.loads(session_headers),dict):raise ValueError('authenticated session headers required')
  if allowed_people is not None and (not isinstance(allowed_people,list) or any(not isinstance(n,str) or not n for n in allowed_people)):raise ValueError('invalid contact authorization')
  root=self.app.submit_task(instruction,constraints,task_id,budget);self.runtime.agent_state[root]['require_event_subscription']=True
  self._state().setdefault('skill_contacts',{})[root]={};self._state().setdefault('skill_sessions',{})[root]={'headers':session_headers,'allowed_people':deepcopy(allowed_people)}
  return root
 @_serialized
 def submit_skill_plan(self,instruction,plan,contacts,task_id=None,budget=30,constraints=None,completion_contract=None):
  if type(budget) is not int or budget<0:raise ValueError('invalid skill inference budget')
  if not isinstance(contacts,dict) or not contacts:raise ValueError('authorized contacts required')
  if 'request_reply' not in self.runtime.registry.actions:raise ValueError('workplace reply capability unavailable')
  for name,contact in contacts.items():
   if not isinstance(name,str) or not name or not isinstance(contact,dict) or not {'room_id','sender','headers'}<=set(contact) or set(contact)-{'room_id','sender','headers','question'}:raise ValueError('invalid contact')
   if 'question' in contact and (not isinstance(contact['question'],str) or not contact['question']):raise ValueError('invalid entity question')
   self.backend.validate('request_reply',{'room_id':contact['room_id'],'sender':contact['sender'],'headers':contact['headers'],'text':'validation'})
  from tulga.runtime.unified.skills import SkillPlan
  checked=SkillPlan.model_validate(plan) if isinstance(plan,dict) else plan
  for step in checked.steps:
   recipients=step.inputs.get('recipients') if step.skill=='collect_information' else [step.inputs.get('recipient')] if step.skill in ('request_information','notify') else []
   if isinstance(recipients,list) and any(not (isinstance(name,dict) and set(name)=={'$output'}) and (not isinstance(name,str) or name not in contacts) for name in recipients):raise PermissionError('skill recipient is not authorized')
  root=self.skill_runner.install(instruction,checked,task_id,constraints=constraints,completion_contract=completion_contract)
  self._state().setdefault('skill_contacts',{})[root]=deepcopy(contacts)
  self.skill_runner.state.setdefault('budgets',{})[root]={'remaining':budget,'calls':0}
  return root
