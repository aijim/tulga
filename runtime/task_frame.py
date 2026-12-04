from dataclasses import dataclass, field

@dataclass
class TaskFrame:
    id: str
    goal: str
    parent: str | None = None
    constraints: list[str] = field(default_factory=list)
    inputs: list[str] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)
    status: str = 'pending'

class FrameManager:
    def __init__(self):
        self.frames = {}

    def add(self, frame):
        if frame.id in self.frames or (frame.parent is not None and frame.parent not in self.frames):
            raise ValueError('duplicate frame or unknown parent')
        self.frames[frame.id] = frame
        return frame

    def ancestors(self, frame_id):
        frame = self.frames[frame_id]
        result = []
        while frame.parent is not None:
            frame = self.frames[frame.parent]
            result.append(frame.id)
        return result

    def visible(self, frame_id, binding):
        return binding.visibility == 'global' or binding.scope == frame_id or (binding.visibility == 'descendants' and binding.scope in self.ancestors(frame_id))

    def constraints_for(self, frame_id):
        return [constraint for fid in reversed(self.ancestors(frame_id)) for constraint in self.frames[fid].constraints] + self.frames[frame_id].constraints

    def complete(self, frame_id, store, memory):
        frame = self.frames[frame_id]
        children = [f for f in self.frames.values() if f.parent == frame_id and f.status not in {'completed', 'cancelled'}]
        if children:
            raise ValueError('frame has active children')
        for binding_id in frame.outputs:
            b = store.get_binding(binding_id)
            if b.scope != frame_id or b.resolution != 'resolved' or b.validity != 'valid':
                raise ValueError(f'output is not a valid local binding: {binding_id}')
        if frame.parent:
            for binding_id in frame.outputs:
                store.export_binding(binding_id, frame.parent)
        memory.record('frame_completed', {'frame_id': frame_id, 'outputs': frame.outputs[:]})
        for b in store.find_bindings(scope=frame_id):
            if b.id not in frame.outputs:
                store.archive_binding(b.id)
        frame.status = 'completed'
