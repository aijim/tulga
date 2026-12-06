"""A3.1: initially flat execution with explicit, validated selective frame transitions."""
import json,uuid
from tulga.adapters.tau2.hierarchical_agent import HierarchicalTauAgent
from tulga.runtime.unified.completion_contract import validate_contract

class AdaptiveTauAgent(HierarchicalTauAgent):
 def __init__(self,*args,**kwargs):super().__init__(*args,**kwargs);self.queued_action=None;self.next_goal=None;self.last_decision=None
 def generate_next_message(self,message,state):
  self._current_state=state
  try:return super().generate_next_message(message,state)
  finally:self._current_state=None
 def _open_frame(self,state):
  # A frame is created deterministically; it may serve a short sequence or the whole task.
  fid='frame_'+uuid.uuid4().hex;goal=self.next_goal or 'Assist the user while following the policy';self.next_goal=None
  inputs=[b.id for b in state.runtime.store.find_bindings(scope='tau') if b.visibility in ('descendants','global')]
  state.runtime.create_subtask('tau',goal,inputs=inputs,task_id=fid);state.a3_memory.setdefault('frame_contracts',{})[fid]={};state.local_messages[fid]=[];state.active_frame=fid;state.a3_memory['active_frame']=fid;self.lifecycle.append({'event':'created','frame':fid,'goal':goal,'inputs':inputs})
 def _call(self,purpose,data):
  if purpose=='action_planning':
   if self.queued_action is not None:
    d=self.queued_action;self.queued_action=None;self.last_decision=d;return d
   data['instruction']+=' Stay in the current frame for related operations; do not complete after each tool. To complete, use {"kind":"complete","contract":{"outputs":["local binding IDs"],"checks":[]},"next_goal":"...","next_action":{"kind":"tool","name":"...","arguments":{...}}}. Export only results needed later. Checks can be resolved, type, field_exists, equals, action_completed. next_goal and next_action are optional. You may continue directly without completing the frame. To revise an active frame use {"kind":"revise_frame","goal":"...","inputs":[...],"next_action":{...}}.'
  d=super()._call(purpose,data)
  if purpose=='action_planning' and d.get('kind')=='revise_frame':
   state=self._current_state;fid=state.active_frame;goal=d.get('goal');inputs=d.get('inputs');next_action=d.get('next_action')
   if not isinstance(goal,str) or not goal.strip() or not isinstance(inputs,list) or any(not isinstance(x,str) for x in inputs):raise ValueError('invalid revision')
   for bid in inputs:
    b=state.runtime.retrieve_binding(fid,bid)
    if b.scope!='tau' or b.visibility not in ('descendants','global'):raise ValueError('revision input must be visible parent binding')
   if not isinstance(next_action,dict) or next_action.get('kind') not in ('tool','respond'):raise ValueError('revision requires next action')
   if next_action['kind']=='tool':
    validator=self._validators().get(next_action.get('name'))
    if validator is None:raise ValueError('unknown next action')
    validator(next_action.get('arguments'))
   elif not isinstance(next_action.get('text'),str):raise ValueError('invalid response')
   state.runtime.frames[fid].goal=goal;state.runtime.frames[fid].inputs=list(inputs);state.runtime._event(fid,'frame_revised',{'goal':goal,'inputs':inputs});self.lifecycle.append({'event':'revised','frame':fid,'goal':goal,'inputs':inputs});d=next_action
  self.last_decision=d;return d
 def _complete(self,state):
  fid=state.active_frame;r=state.runtime;d=self.last_decision or {};contract=d.get('contract')
  if contract is None:raise ValueError('explicit completion contract required')
  outputs=validate_contract(r,fid,contract)
  # Preflight the runtime's declared output contract and lifecycle before
  # changing visibility. A rejected proposal must not alter binding state.
  frame=r.frames[fid]
  if frame.status!='active':raise ValueError('task is not active')
  if any(child.parent==fid and child.status not in ('completed','cancelled') for child in r.frames.values()):raise ValueError('active children remain')
  if frame.outputs and set(outputs)!=set(frame.outputs):raise ValueError('output contract mismatch')
  next_goal=d.get('next_goal');next_action=d.get('next_action')
  if next_goal is not None and (not isinstance(next_goal,str) or not next_goal.strip()):raise ValueError('invalid next goal')
  if next_action is not None:
   if not isinstance(next_action,dict) or next_action.get('kind') not in ('tool','respond'):raise ValueError('invalid next action')
   if next_action['kind']=='tool':
    name=next_action.get('name');validator=self._validators().get(name)
    if validator is None:raise ValueError('unknown next action')
    validator(next_action.get('arguments'))
   elif not isinstance(next_action.get('text'),str):raise ValueError('invalid response')
  # All validation happens before any lifecycle transition or external action.
  excluded=[b.id for b in r.store.find_bindings(scope=fid) if b.id not in outputs]
  for bid in outputs:r.store._bindings[bid].visibility='descendants'
  local=state.local_messages[fid];r.complete_task(fid,outputs);state.archived_messages[fid]=local;state.local_messages[fid]=[]
  self.lifecycle.append({'event':'completed','frame':fid,'outputs':outputs,'excluded':excluded,'archived_messages':len(local),'archived_characters':len(json.dumps(local,ensure_ascii=False))})
  state.active_frame=None;state.a3_memory['active_frame']=None;self.next_goal=next_goal;self.queued_action=next_action
