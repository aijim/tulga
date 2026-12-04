"""Run the existing TULGA skill executor at Temporal activity boundaries."""
import json,tempfile
from pathlib import Path
from temporalio import activity
from agent.model_client import ModelResponse
from runtime.unified import TaskRuntime
from runtime.unified.events import Event
from runtime.unified.skills import SkillExecutor,SkillPlanner
from workflows.meeting_feedback import SimulatedMessenger,registry

class SyntheticInterpreter:
    def complete(self,prompt):
        value=json.loads(prompt)['observation']['response']['text']
        return ModelResponse(json.dumps({'status':'resolved','value':value}))

def _runner(snapshot=None):
    messenger=SimulatedMessenger();actions=registry(messenger)
    if snapshot is None:runtime=TaskRuntime(actions)
    else:
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'snapshot.json';path.write_text(json.dumps(snapshot));runtime=TaskRuntime.load(path,actions)
    return runtime,SkillExecutor(runtime,SkillPlanner(SyntheticInterpreter())),messenger

def _out(runtime):
    subscriptions=runtime.agent_state['__event_manager__']['subscriptions']
    pending=[s['match']['correlation_id'] for s in subscriptions.values() if s['status']=='waiting' and runtime.frames[s['frame_id']].status=='waiting']
    complete=runtime.frames['temporal_demo'].status=='completed'
    return {'snapshot':runtime.snapshot(),'pending':pending,'complete':complete,
            'result':runtime.retrieve_binding('temporal_demo','temporal_demo:responses').value if complete else None}

@activity.defn(name='tulga.prototype.start')
async def start_collection(request):
    runtime,runner,messenger=_runner()
    plan={'steps':[{'id':'collect','skill':'collect_information','goal':'Collect responses',
                    'inputs':{'recipients':request['recipients'],'requirement':'a text response','expected_type':'str',
                              'question':'Please respond','deadline':request['deadline']},'output':'responses'}]}
    runner.install('Collect responses',plan,'temporal_demo');runner.run_until_idle()
    result=_out(runtime);result['simulated_sends']=len(messenger.messages);return result

@activity.defn(name='tulga.prototype.deliver')
async def deliver_event(request):
    runtime,runner,_=_runner(request['snapshot']);event=request['event']
    if event['kind']=='timeout':runner.run_until_idle(now=request['deadline'])
    else:
        runner.events.receive(Event(event['id'],'message_received',event['timestamp'],'temporal_prototype',
                                    {'text':event['text']},correlation_id=event['correlation_id']))
        runner.run_until_idle()
    return _out(runtime)
