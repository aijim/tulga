"""Logical state/history views over snapshots; no database or independent persistence."""
from typing import Protocol
from copy import deepcopy
class CurrentState(Protocol):
    def current_state(self)->dict: ...
class HistoricalRecords(Protocol):
    def history(self)->dict: ...
class SnapshotViews:
    def __init__(self,runtime):self.runtime=runtime
    def current_state(self):
        r=self.runtime;s=r.agent_state.get('__event_manager__',{})
        return deepcopy({'frames':r.snapshot()['frames'],'bindings':r.snapshot()['bindings'],'subscriptions':s.get('subscriptions',{}),'timers':s.get('timers',{}),'agent_state':{k:v for k,v in r.agent_state.items() if k!='__event_manager__'}})
    def history(self):
        r=self.runtime;s=r.agent_state.get('__event_manager__',{})
        return deepcopy({'events':s.get('inbox',{}),'transitions':r.events,'action_receipts':r.receipts,'inference':s.get('decisions',[]),'failures':s.get('failures',[])})
