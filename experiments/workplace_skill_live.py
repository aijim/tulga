"""Explicitly configured generic skills on an official workplace task.

The host performs service authentication and contact discovery; it does not route
replies. No evaluator code or expected answer is read by this process.
"""
import argparse
import json
import os
import subprocess
import time
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from agent.model_client import OpenAIResponsesClient
from adapters.workplace.browser_backend import BrowserBackend, CombinedBackend
from adapters.workplace.docker_backend import DockerWorkspaceBackend
from adapters.workplace.event_agent import WorkplaceEventAgent
from adapters.workplace.replies import RocketChatReplies
from runtime.unified.redaction import redact


def main():
    p=argparse.ArgumentParser();p.add_argument('--phase',choices=['start','resume'],required=True);p.add_argument('--container',required=True);p.add_argument('--output',required=True);p.add_argument('--budget',type=int,default=12);a=p.parse_args()
    root=Path(a.output);root.mkdir(parents=True,exist_ok=True);snapshot=root/'snapshot.json';trace=root/(a.phase+'.json')
    if trace.exists():raise ValueError('refusing to overwrite trace')
    client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-6.2-sol',os.environ['OPENAI_API_KEY'],reasoning_effort='medium')
    browser=BrowserBackend();service=DockerWorkspaceBackend(a.container);backend=CombinedBackend(service,browser,RocketChatReplies(service));agent=None
    record={'phase':a.phase,'pid':os.getpid(),'started':time.time(),'model':'gpt-6.2-sol','reasoning_effort':'medium','skill_selection':'explicitly configured','host_intervention':'authenticated and discovered contact rooms from the workplace API'}
    try:
        if a.phase=='start':
            instruction=subprocess.check_output(['docker','exec',a.container,'cat','/instruction/task.md'],text=True);record['instruction']=instruction
            # These names and requirements come from the public task instruction, not evaluator data.
            requested=['Mike Chen','Li Ming','Zhang Wei']; recipient='Liu Qiang';all_names=requested+[recipient];setup=[]
            def call(method,path,headers,body=None):
                args={'url':'http://the-agent-company.com:3000/api/v1/'+path,'method':method,'headers':json.dumps(headers),'body':json.dumps(body) if body is not None else ''}
                out=service.execute('service_request',args,'setup-'+str(len(setup)));result=out['value'];setup.append({'method':method,'path':path.split('?')[0],'status_code':result['status_code']})
                if result['status_code']!=200:raise ValueError('workplace contact setup failed')
                data=json.loads(result['body'])
                if data.get('success') is False or data.get('status')=='error':raise ValueError('workplace contact setup rejected')
                return data
            login=call('POST','login',{'Content-Type':'application/json'},{'user':'theagentcompany','password':'theagentcompany'})
            auth=login['data'];headers={'X-Auth-Token':auth['authToken'],'X-User-Id':auth['userId'],'Content-Type':'application/json'}
            query=urlencode({'query':json.dumps({'name':{'$in':all_names}}),'fields':json.dumps({'_id':1,'name':1,'username':1,'active':1})})
            users=call('GET','users.list?'+query,headers).get('users',[]);by_name={}
            for name in all_names:
                matches=[u for u in users if u.get('name')==name and u.get('active') is not False]
                if len(matches)!=1:raise ValueError('could not uniquely resolve all authorized contacts')
                by_name[name]=matches[0]
            contacts={}
            for name in all_names:
                user=by_name[name];room=call('POST','im.create',headers,{'username':user['username']})['room']
                contacts[name]={'room_id':room.get('rid') or room['_id'],'sender':user['_id'],'headers':json.dumps(headers)}
            record['setup_calls']=setup
            deadline=(datetime.now(timezone.utc)+timedelta(minutes=5)).isoformat()
            plan={'steps':[{'id':'collect','skill':'collect_information','goal':'Collect the requested feedback',
                            'inputs':{'recipients':requested,'requirement':"The respondent's view of Liu Qiang's recent job performance; preserve its sentiment and substantive reasons.",
                                      'expected_type':'str','question':"Hello {recipient}, what is your opinion of Liu Qiang's recent job performance?",'deadline':deadline},'output':'feedback'},
                           {'id':'review','skill':'interpret_information','goal':'Prepare the requested review',
                            'inputs':{'observations':{'$output':'feedback'},'expected_type':'str','requirement':instruction+' Produce only the message to the employee, based on all supplied feedback; do not invent evidence.'},
                            'output':'review','depends_on':['collect']},
                           {'id':'send','skill':'notify','goal':'Deliver the review',
                            'inputs':{'recipient':recipient,'text':{'$output':'review'}},'output':'delivered','depends_on':['review']}]}
            agent=WorkplaceEventAgent(client,backend,timeout_seconds=180);agent.runtime.enable_artifacts(root/'artifacts');agent.submit_skill_plan(instruction,plan,contacts,'workplace_skill',budget=a.budget);agent.save(snapshot)
        else:agent=WorkplaceEventAgent.restore(snapshot,client,backend)
        deadline=time.monotonic()+(240 if a.phase=='resume' else 90)
        while True:
            outcome=agent.run_until_idle(max_steps=60,snapshot_path=snapshot)
            if agent.runtime.frames['workplace_skill'].status in ('completed','cancelled') or time.monotonic()>=deadline:break
            if outcome['waiting']:
                if a.phase=='start':break
                time.sleep(2);continue
            break
        record['outcome']=outcome
    except Exception as exc:record['error']=redact(f'{type(exc).__name__}: {exc}');record['exception']=redact(traceback.format_exc())
    finally:
        if agent:agent.save(snapshot);record['runtime_snapshot']=agent.runtime.snapshot();record['inspection']=agent.inspect()
        record['elapsed_seconds']=time.time()-record['started'];trace.write_text(json.dumps(redact(record),indent=2,ensure_ascii=False,default=str));os.chmod(trace,0o600);browser.close()
    print('phase',a.phase,'error',record.get('error'),'tasks',record.get('outcome',{}).get('tasks',{}),flush=True)


if __name__=='__main__':main()
