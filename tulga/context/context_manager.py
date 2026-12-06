from tulga.context.structural_selector import select_structural
from tulga.context.semantic_selector import select_semantic
from tulga.context.belief_retriever import retrieve_beliefs

def build_context(state, frame_id, query, required_ids=None, limit=None, belief_store=None, belief_requests=None):
    visible = select_structural(state.bindings, state.frames, frame_id)
    by_id = {b.id: b for b in visible}
    required_ids = list(required_ids or [])
    missing = [i for i in required_ids if i not in by_id]
    if missing:
        raise ValueError(f'required bindings are not visible: {missing}')
    required = [by_id[i] for i in dict.fromkeys(required_ids)]
    extras = select_semantic([b for b in visible if b.id not in required_ids], query, limit)
    return {'goal': state.frames.frames[frame_id].goal, 'constraints': state.constraints + state.frames.constraints_for(frame_id),
            'bindings': [b.as_dict() for b in required + extras],
            'beliefs': retrieve_beliefs(belief_store, belief_requests or {}) if belief_store else {}}
