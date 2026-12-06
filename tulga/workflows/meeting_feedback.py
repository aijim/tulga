"""Simulated, event-driven meeting feedback workflow using the general task runtime."""
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from openpyxl import Workbook
from tulga.runtime.unified import TaskRuntime,Action,ActionRegistry

class SimulatedMessenger:
    def __init__(self):self.messages={};self.failures=0
    def send(self,recipient,text,key):
        payload={'recipient':recipient,'text':text,'key':key}
        if key in self.messages:
            if self.messages[key]!=payload:raise ValueError('message key collision')
            return {'message_id':key}
        if self.failures:self.failures-=1;raise RuntimeError('simulated delivery failure')
        self.messages[key]=payload;return {'message_id':key}

def report(path,rows):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True);book=Workbook();sheet=book.active;sheet.title='Feedback';sheet.append(['Attendee','Feedback','Score'])
    for row in rows:
        # Prevent spreadsheet formula injection from untrusted text.
        values=[row['name'],row.get('feedback'),row.get('score')]
        sheet.append([("'"+v if isinstance(v,str) and v.startswith(('=','+','-','@','\t','\r')) else v) for v in values])
    book.save(p);return {'path':str(p),'rows':len(rows)}

def generate_feedback_artifact(attendees,responses,path):
    """Create the existing feedback workbook from collected responses."""
    by_name={r['name']:r['value'] for r in responses};rows=[]
    for name in attendees:
        value=by_name.get(name);value=value if isinstance(value,dict) else {}
        if value and (not isinstance(value.get('feedback'),str) or type(value.get('score')) is not int or not 1<=value['score']<=5):raise ValueError('invalid feedback record')
        rows.append({'name':name,'feedback':value.get('feedback'),'score':value.get('score')})
    return report(path,rows)

def registry(messenger):
    r=ActionRegistry();r.artifact_fn=generate_feedback_artifact;r.register(Action('send_message',messenger.send,{'recipient':'str','text':'str','key':'str'},'dict',kind='external'))
    r.register(Action('write_report',report,{'path':'str','rows':'list'},'dict',kind='deterministic'));return r

def parse_time(value):
    dt=datetime.fromisoformat(value.replace('Z','+00:00'))
    if dt.tzinfo is None:raise ValueError('timestamp must include timezone')
    return dt

def person_id(name):return sha256(name.encode('utf8')).hexdigest()[:20]

class MeetingFeedback:
    ROOT='meeting';ACQUIRE='meeting_attendees'
    def __init__(self,runtime,messenger):self.runtime=runtime;self.messenger=messenger
    @classmethod
    def create(cls,messenger,deadline,report_path):
        parse_time(deadline);rt=TaskRuntime(registry(messenger));rt.create_task('Collect all-hands feedback and generate a spreadsheet', ['Leave missing responses empty','Scores must be integers from 1 to 5'],task_id=cls.ROOT)
        rt.create_binding(cls.ROOT,{'id':'meeting_config','name':'deadline and report path','data_type':'dict','visibility':'descendants'})
        rt.resolve_binding(cls.ROOT,'meeting_config',{'deadline':deadline,'report_path':str(report_path)},{'source':'task request'})
        rt.create_subtask(cls.ROOT,'Ask Mary for the attendee list',outputs=['attendees'],task_id=cls.ACQUIRE)
        rt.create_binding(cls.ACQUIRE,{'id':'attendees','name':'all-hands attendees','data_type':'list','visibility':'descendants'})
        return cls(rt,messenger)
    @classmethod
    def load(cls,path,messenger):return cls(TaskRuntime.load(path,registry(messenger)),messenger)
    def save(self,path):self.runtime.save(path)
    def _config(self):return self.runtime.retrieve_binding(self.ROOT,'meeting_config').value
    def _attendees(self):
        try:return self.runtime.retrieve_binding(self.ROOT,'attendees').value
        except (KeyError,PermissionError):return None
    def _send(self,frame,recipient,text,key):return self.runtime.execute_action(frame,'send_message',{'recipient':recipient,'text':text,'key':key},idempotency_key=key)
    def _frame_for(self,name):
        base='feedback_'+person_id(name)
        matches=[fid for fid in self.runtime.frames if fid==base or fid.startswith(base+'_')]
        return matches[-1] if matches else None
    def _response_id(self,fid):return 'response_'+fid[len('feedback_'):]
    def _start_person(self,name):
        rt=self.runtime;base='feedback_'+person_id(name);current=self._frame_for(name)
        if current and rt.frames[current].status!='cancelled':return current
        fid=base if current is None else base+'_'+str(sum(x==base or x.startswith(base+'_') for x in rt.frames)+1)
        bid=self._response_id(fid)
        rt.create_subtask(self.ROOT,'Collect feedback from '+name,inputs=['attendees'],outputs=[bid],task_id=fid)
        rt.create_binding(fid,{'id':bid,'name':'feedback from '+name,'data_type':'dict'})
        return fid
    def advance(self,now):
        rt=self.runtime;now_dt=parse_time(now)
        if rt.frames[self.ROOT].status=='completed':return 'completed'
        if self._attendees() is None:
            if now_dt>=parse_time(self._config()['deadline']):return 'blocked_missing_attendees'
            f=rt.frames[self.ACQUIRE]
            if f.status=='active':
                self._send(self.ACQUIRE,'Mary','Please provide the all-hands attendee names.','ask_attendees')
                rt.suspend_task(self.ACQUIRE,{'kind':'attendees','sender':'Mary'})
            return 'waiting_attendees'
        if now_dt>=parse_time(self._config()['deadline']):return self.finish()
        for name in self._attendees():
            fid=self._start_person(name);f=rt.frames[fid]
            if f.status=='active':
                key='request_'+fid;self._send(fid,name,'Please share feedback and a score from 1 to 5.',key)
                rt.suspend_task(fid,{'kind':'feedback','sender':name})
        if all(rt.frames[self._frame_for(n)].status=='completed' for n in self._attendees()):return self.finish()
        return 'waiting_feedback'
    def observe(self,observation,now):
        rt=self.runtime;now_dt=parse_time(now)
        # Duplicate delivery is idempotent; conflicting reuse is rejected by the runtime.
        if observation.get('id') in rt.observations:
            rt.receive_observation(observation);return 'duplicate'
        if rt.frames[self.ROOT].status=='completed':rt.receive_observation(observation);return 'closed'
        if now_dt>=parse_time(self._config()['deadline']):rt.receive_observation(observation);return 'late'
        kind=observation.get('kind')
        if kind=='attendees' and observation.get('sender')=='Mary':
            names=observation.get('names')
            if not isinstance(names,list) or any(not isinstance(x,str) or not x.strip() for x in names):raise ValueError('attendees must be nonempty names')
            names=[x.strip() for x in names]
            if len(set(names))!=len(names):raise ValueError('attendee names must be unique')
            old=self._attendees()
            if old is None:
                f=rt.frames[self.ACQUIRE]
                if f.status!='waiting':raise ValueError('attendee request is not waiting')
                rt.resume_task(self.ACQUIRE,observation);rt.resolve_binding(self.ACQUIRE,'attendees',names,{'observation_id':observation['id']});rt.complete_task(self.ACQUIRE)
            else:
                rt.receive_observation(observation);rt.update_binding(self.ROOT,'attendees',names,{'observation_id':observation['id']})
                for name in set(old)-set(names):
                    fid=self._frame_for(name)
                    if fid in rt.frames and rt.frames[fid].status not in ('completed','cancelled'):rt.cancel_task(fid,'attendee removed')
            return 'attendees_updated'
        if kind=='feedback':
            name=observation.get('sender');attendees=self._attendees()
            if attendees is None or name not in attendees:rt.receive_observation(observation);return 'unknown_attendee'
            fid=self._frame_for(name)
            if fid not in rt.frames or rt.frames[fid].status!='waiting':rt.receive_observation(observation);return 'not_waiting'
            text=observation.get('feedback');score=observation.get('score')
            if not isinstance(text,str) or not text.strip() or type(score) is not int or not 1<=score<=5:
                rt.receive_observation(observation);return 'invalid_feedback'
            rt.resume_task(fid,observation);bid=self._response_id(fid);rt.resolve_binding(fid,bid,{'name':name,'feedback':text,'score':score},{'observation_id':observation['id']});rt.complete_task(fid);return 'feedback_recorded'
        rt.receive_observation(observation);return 'unhandled'
    def finish(self):
        rt=self.runtime;names=self._attendees()
        if names is None:return 'blocked_missing_attendees'
        rows=[]
        for name in names:
            fid=self._frame_for(name);bid=self._response_id(fid) if fid else None
            try:record=rt.retrieve_binding(self.ROOT,bid).value
            except (KeyError,PermissionError):record={'name':name,'feedback':None,'score':None}
            rows.append(record)
            if fid in rt.frames and rt.frames[fid].status not in ('completed','cancelled'):rt.cancel_task(fid,'deadline reached')
        if 'report' not in rt.store._bindings:rt.create_binding(self.ROOT,{'id':'report','name':'feedback spreadsheet','data_type':'dict'})
        rt.execute_action(self.ROOT,'write_report',{'path':self._config()['report_path'],'rows':rows},'report',idempotency_key='generate_report')
        rt.complete_task(self.ROOT,outputs=['report']);return 'completed'
