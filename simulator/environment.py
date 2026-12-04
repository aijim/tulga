from copy import deepcopy
from simulator.event_queue import EventQueue

class Environment:
    def __init__(self, facts=None):
        self.facts = deepcopy(facts or {})
        self.messages = []
        self.events = EventQueue()

    def query(self, key):
        return deepcopy(self.facts[key])

    def send_message(self, recipient, message):
        record = {'id': f'msg_{len(self.messages) + 1}', 'recipient': recipient, 'message': message}
        self.messages.append(record)
        return deepcopy(record)
