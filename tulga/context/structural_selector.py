def select_structural(store, frames, frame_id, required_ids=None):
    required = set(required_ids) if required_ids is not None else None
    return [b for b in store.find_bindings() if frames.visible(frame_id, b) and (required is None or b.id in required)]
