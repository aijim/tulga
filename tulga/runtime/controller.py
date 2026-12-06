from tulga.runtime.memory import Memory
from tulga.runtime.task_state import TaskState

class Controller:
    def __init__(self, state=None, memory=None):
        self.state = state or TaskState()
        self.memory = memory or Memory()
        self.actions = {}

    def register(self, action):
        if action.name in self.actions:
            raise ValueError('duplicate action')
        self.actions[action.name] = action

    def execute(self, action_name, arguments, output_binding=None):
        action = self.actions[action_name]
        action.validate(arguments)
        result = action.execute(**arguments)
        if output_binding is not None:
            self.state.bindings.resolve_binding(output_binding, result, {'action': action_name})
        self.memory.record('action_executed', {'action': action_name, 'arguments': arguments, 'result': result})
        return result

    def next_runnable_frame(self):
        return next((f for f in self.state.frames.frames.values() if f.status in {'pending', 'running'}), None)

    def task_finished(self):
        frames = self.state.frames.frames.values()
        return bool(self.state.frames.frames) and all(f.status in {'completed', 'cancelled'} for f in frames)
