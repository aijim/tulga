"""Subprocess fixture for the public project application's real restoration."""
import json,sys
from datetime import datetime,timedelta,timezone
from pathlib import Path
from tulga.examples.project_app import ProjectReportingApp
from tulga import TulgaAgent
from tests.test_hybrid_agent import FakeClient
from tests.test_workplace_skill_collection import Backend,contacts

class ProjectBackend(Backend):
 def list_capabilities(self):return super().list_capabilities()+[{'name':'write_file','description':'write a file','inputs':{'path':'str','content':'str'}}]
 def validate(self,name,args):
  if name=='write_file':
   if set(args)!={'path','content'}:raise ValueError('invalid write')
   return args
  return super().validate(name,args)
 def execute(self,name,args,eid):
  if name=='write_file':self.actions.append({'name':name,'args':args,'id':eid});return {'status':'completed','value':{'path':args['path']}}
  return super().execute(name,args,eid)

def main():
 phase=sys.argv[1];path=Path(sys.argv[2]);backend=ProjectBackend()
 if phase=='start':
  seconds=int(sys.argv[3]);deadline=(datetime.now(timezone.utc)+timedelta(seconds=seconds)).isoformat()
  agent=TulgaAgent(FakeClient([]),backend,timeout_seconds=None)
  app=ProjectReportingApp.start(agent,path,'project',inputs={'project':'Demo','people':['A','B'],'deadline':deadline,'output_path':'/workspace/report.md'},contacts={k:v for k,v in contacts().items() if k in ('A','B')},approved=True)
  app.advance();print(json.dumps({'status':app.status()['status'],'pending':len(app.status()['pending'])}));return
 client=FakeClient([{'status':'resolved','value':'update B'},{'status':'resolved','value':'update A'},{'status':'resolved','value':'# Project report'}])
 app=ProjectReportingApp.restore(path,'project',client,backend);pending=app.status()['pending']
 if phase=='resume':
  for item in reversed(pending):app.deliver_observation(item['id'],{'status':'completed','value':{'msg':'update'}})
  app.advance();sent=app.approve_and_deliver('manager',lambda recipient,text:{'recipient':recipient,'text':text},approved=True)
  print(json.dumps({'status':app.status()['status'],'sent':sent,'messages':len([a for a in backend.actions if a['name']=='request_reply'])}));return
 app.advance();app.advance();late=app.deliver_observation(pending[-1]['id'],{'status':'completed','value':{'msg':'late'}})
 print(json.dumps({'status':app.status()['status'],'late_applied':late,'report':any(b['name']=='report' for b in app.results())}))
if __name__=='__main__':main()
