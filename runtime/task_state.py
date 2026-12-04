from dataclasses import dataclass, field
from runtime.binding_store import BindingStore
from runtime.task_frame import FrameManager

@dataclass
class TaskState:
    bindings: BindingStore = field(default_factory=BindingStore)
    frames: FrameManager = field(default_factory=FrameManager)
    goals: list[str] = field(default_factory=list)
    constraints: list[str] = field(default_factory=list)
