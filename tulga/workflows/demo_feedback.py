"""Produce a simulated meeting report; no external messages are sent."""
import argparse,json,time
from pathlib import Path
from tulga.workflows.meeting_feedback import MeetingFeedback,SimulatedMessenger

def main():
 p=argparse.ArgumentParser();p.add_argument('--output',type=Path,default=Path('results/meeting_feedback_demo.xlsx'));p.add_argument('--state',type=Path,default=Path('results/meeting_feedback_demo.json'));p.add_argument('--metrics',type=Path,default=Path('results/meeting_feedback_demo_metrics.json'));a=p.parse_args()
 started=time.monotonic();m=SimulatedMessenger();w=MeetingFeedback.create(m,'2026-12-10T12:00:00+00:00',a.output);now='2026-12-09T12:00:00+00:00'
 w.advance(now);w.observe({'id':'attendee-list','kind':'attendees','sender':'Mary','names':['Alice','Bob']},now);w.advance(now)
 context=json.dumps(w.runtime.build_context('meeting','status'),ensure_ascii=False)
 w.observe({'id':'alice-feedback','kind':'feedback','sender':'Alice','feedback':'The all-hands was informative.','score':4},now);w.save(a.state)
 w=MeetingFeedback.load(a.state,m);w.advance('2026-12-10T12:00:00+00:00');w.save(a.state)
 metrics={'model_calls':0,'simulated_messages':len(m.messages),'action_executions':sum(e['kind']=='action_executed' for e in w.runtime.events),'resumes':sum(e['kind']=='resumed' for e in w.runtime.events),'context_characters_at_wait':len(context),'elapsed_seconds':round(time.monotonic()-started,4),'scope':'single deterministic simulated demo; context size is characters, not tokens'}
 a.metrics.parent.mkdir(parents=True,exist_ok=True);a.metrics.write_text(json.dumps(metrics,indent=2));print(f'Report: {a.output}; snapshot: {a.state}; metrics: {a.metrics}')
if __name__=='__main__':main()
