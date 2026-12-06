"""W2: the existing adaptive planner with bounded binding views."""
from tulga.adapters.tau2.adaptive_agent import AdaptiveTauAgent
from tulga.runtime.artifacts.views import binding_view

class ArtifactTauAgent(AdaptiveTauAgent):
    def _call(self,purpose,data):
        if purpose=='action_planning' and isinstance(data.get('active_context'),dict):
            context=data['active_context'];views=[]
            for b in context.get('bindings',[]):
                physical=self._current_state.runtime.store._bindings.get(b['id'])
                view=binding_view(b,'auto')
                if physical and physical.artifact_ref:view['artifact_ref']=physical.artifact_ref
                views.append(view)
            runtime=self._current_state.runtime;frame=self._current_state.active_frame
            visible=set(runtime.frames[frame].inputs)|{b.id for b in runtime.store.find_bindings(scope=frame)}
            for b in runtime.find_bindings(frame):
                if b.id in visible and b.resolution=='unresolved' and b.validity=='valid':
                    views.append({'id':b.id,'name':b.name,'type':b.data_type,'meaning':b.meaning,'view':'identity','resolution':'unresolved','size_bytes':0})
            context['bindings']=views
            runtime.agent_state.setdefault('__artifact_views__',[]).append([{'id':v['id'],'view':v['view'],'size_bytes':v['size_bytes']} for v in views])
            data['instruction']+=' Large bindings are partial views, not complete values. Use inspect_binding with the binding ID and appropriate operation to retrieve omitted information. Small bindings show complete values.'
        return super()._call(purpose,data)

from tulga.adapters.workplace.agent import WorkplaceAgent
from tulga.adapters.workplace.inspection import BindingInspectionBackend

class W2WorkplaceAgent(WorkplaceAgent):
    def __init__(self,client,backend,instruction,policy=None,completion_contract=None,artifact_root=None,**kwargs):
        super().__init__(client,backend,instruction,policy,completion_contract,agent_class=ArtifactTauAgent,**kwargs)
        inspectors=[b for b in getattr(backend,'backends',[]) if isinstance(b,BindingInspectionBackend)]
        if len(inspectors)!=1:raise ValueError('exactly one binding inspector required')
        inspectors[0].agent=self
        if artifact_root:self.state.runtime.enable_artifacts(artifact_root)
