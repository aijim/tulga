"""Read-only JSON snapshot inspector. Usage: python -m runtime.unified.inspect snapshot.json"""
import argparse,json
from tulga.runtime.unified.core import TaskRuntime

def main():
 p=argparse.ArgumentParser();p.add_argument('snapshot');a=p.parse_args();r=TaskRuntime.load(a.snapshot);s=r.agent_state.get('__event_manager__',{})
 print(json.dumps({'frames':{k:{'goal':f.goal,'parent':f.parent,'status':f.status,'wait':f.wait} for k,f in r.frames.items()},'bindings':r.store.find_bindings() and [b.as_dict() for b in r.store.find_bindings()] or [],'blocked':s.get('blocked',{}),'inbox':s.get('inbox',{}),'subscriptions':s.get('subscriptions',{}),'timers':s.get('timers',{}),'decisions':s.get('decisions',[]),'failures':s.get('failures',[]),'budgets':{k:v.get('remaining') for k,v in r.agent_state.items() if k!='__event_manager__'}},indent=2,default=str))
if __name__=='__main__':main()
