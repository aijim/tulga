"""State-first workplace prompt projection; historical records remain untouched."""
from tulga.adapters.workplace.artifact_agent import ArtifactTauAgent


def remove_redundant_history(context, runtime, frame):
    """Remove only bookkeeping already represented by visible bindings/actions.

    The original frame history is never changed. Unrecognized events, pending
    actions, errors, and observations without a matching visible binding remain.
    """
    visible={b['id'] for b in context.get('bindings',[]) if 'id' in b}
    pending=runtime.agent_state.get('__skills__',{}).get('pending',{})
    history=context.get('active_history',[]); kept=[]
    for e in history:
        if not isinstance(e,dict) or e.get('frame')!=frame:
            kept.append(e);continue
        kind=e.get('kind');data=e.get('data') or {};remove=False
        if kind=='task_created':
            remove=set(data)=={'parent'} and runtime.frames[frame].parent==data.get('parent')
        elif kind=='binding_resolved':
            remove=set(data)=={'binding'} and data.get('binding') in visible
        elif kind in ('suspended','resumed'):
            if kind=='suspended':
                condition=data.get('condition') or {};eid=condition.get('execution_id') if isinstance(condition,dict) and set(condition)=={'execution_id'} and set(data)=={'condition'} else None
            else:
                oid=data.get('observation_id','');eid=oid[7:] if set(data)=={'observation_id'} and isinstance(oid,str) and oid.startswith('result:') else None
            item=pending.get(eid,{})
            remove=item.get('status')=='completed' and item.get('binding') in visible and item.get('frame')==frame
        if not remove:kept.append(e)
    result=dict(context);result['active_history']=kept
    return result

class StateContextTauAgent(ArtifactTauAgent):
    def _call(self,purpose,data):
        if purpose=='action_planning' and isinstance(data.get('active_context'),dict):
            state=self._current_state
            data=dict(data);data['active_context']=remove_redundant_history(data['active_context'],state.runtime,state.active_frame)
        return super()._call(purpose,data)

from tulga.adapters.workplace.agent import WorkplaceAgent
from tulga.adapters.workplace.inspection import BindingInspectionBackend

class StateContextWorkplaceAgent(WorkplaceAgent):
    def __init__(self,client,backend,instruction,policy=None,completion_contract=None,artifact_root=None,**kwargs):
        super().__init__(client,backend,instruction,policy,completion_contract,agent_class=StateContextTauAgent,**kwargs)
        inspectors=[x for x in getattr(backend,'backends',[]) if isinstance(x,BindingInspectionBackend)]
        if len(inspectors)!=1:raise ValueError('exactly one binding inspector required')
        inspectors[0].agent=self
        if artifact_root:self.state.runtime.enable_artifacts(artifact_root)
