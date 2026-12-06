"""Natural-language observation adapter over the deterministic meeting workflow."""
from tulga.workflows.meeting_feedback import MeetingFeedback,parse_time
from tulga.runtime.unified.planner import Interpretation

class NeuralMeetingFeedback(MeetingFeedback):
    def __init__(self,runtime,messenger,planner):super().__init__(runtime,messenger);self.planner=planner
    @classmethod
    def create(cls,messenger,deadline,report_path,planner):
        base=MeetingFeedback.create(messenger,deadline,report_path);return cls(base.runtime,messenger,planner)
    @classmethod
    def load(cls,path,messenger,planner):
        base=MeetingFeedback.load(path,messenger);return cls(base.runtime,messenger,planner)
    def observe_natural(self,observation,now):
        rt=self.runtime;oid=observation.get('id');sender=observation.get('sender');text=observation.get('text')
        if not isinstance(oid,str) or not oid or not isinstance(sender,str) or not isinstance(text,str):raise ValueError('id, sender and text are required')
        raw_id='raw:'+oid;raw={**observation,'id':raw_id,'original_id':oid}
        if raw_id in rt.observations:
            rt.receive_observation(raw)
            if 'interpreted:'+oid in rt.observations:return 'duplicate'
        else:rt.receive_observation(raw)
        if rt.frames[self.ROOT].status=='completed':return 'closed'
        if parse_time(now)>=parse_time(self._config()['deadline']):return 'late'
        context=rt.build_context(self.ROOT,'observation_interpretation');context['available_actions']=[];context['active_history']=context['active_history'][-4:]
        context['expected_information']='Attendee names from Mary (include partial attendance, exclude absent invitees), attendee feedback and score, or a deadline change from the task owner.'
        proposal=self.planner.interpret_observation(raw,context)
        if isinstance(proposal,dict):proposal=Interpretation.model_validate(proposal)
        if proposal.relevant_facts:rt._event(self.ROOT,'unverified_information',{'observation_id':raw_id,'candidates':proposal.relevant_facts})
        def clarify(question):
            rt._event(self.ROOT,'clarification_requested',{'observation_id':raw_id,'recipient':sender,'question':question})
            self._send(self.ROOT,sender,question,'clarify:'+oid);return 'clarification_requested'
        if proposal.status=='clarify':return clarify(proposal.clarification)
        if proposal.status=='irrelevant':rt.receive_observation({'id':'interpreted:'+oid,'kind':'irrelevant','raw_observation_id':raw_id});return 'irrelevant'
        event={'id':'interpreted:'+oid,'sender':sender,'raw_observation_id':raw_id}
        if proposal.topic=='attendees':
            if sender!='Mary':return clarify('Please ask Mary to confirm the attendee list.')
            if proposal.attendees is None or any(not isinstance(n,str) or not n.strip() for n in proposal.attendees) or len(set(proposal.attendees))!=len(proposal.attendees):return clarify('Could you clarify the attendee names?')
            event.update(kind='attendees',names=proposal.attendees);return self.observe(event,now)
        if proposal.topic=='feedback':
            if sender not in (self._attendees() or []):return clarify('Please confirm your identity and whether you attended.')
            if not proposal.feedback or type(proposal.score) is not int or not 1<=proposal.score<=5:return clarify('Please provide feedback and a score from 1 to 5.')
            fid=self._frame_for(sender)
            if fid and rt.frames[fid].status=='completed':
                bid=self._response_id(fid);rt.receive_observation(event);rt.update_binding(self.ROOT,bid,{'name':sender,'feedback':proposal.feedback,'score':proposal.score},{'observation_id':raw_id});return 'feedback_corrected'
            event.update(kind='feedback',feedback=proposal.feedback,score=proposal.score);return self.observe(event,now)
        if proposal.topic=='deadline':
            if sender!='user' or not proposal.deadline:return clarify('Please ask the task owner to provide a timezone-aware deadline.')
            try:deadline=parse_time(proposal.deadline)
            except (ValueError,AttributeError):return clarify('Please provide a deadline with a timezone.')
            if deadline<=parse_time(now):return clarify('Please provide a future deadline.')
            rt.receive_observation({**event,'kind':'deadline'});config=dict(self._config());config['deadline']=proposal.deadline;rt.update_binding(self.ROOT,'meeting_config',config,{'observation_id':raw_id});return 'deadline_updated'
        return clarify('Could you clarify what you would like me to update?')

class NeuralActionMeetingFeedback(NeuralMeetingFeedback):
    """Predefined meeting frames with model-chosen send/clarification decisions."""
    def _send(self,frame,recipient,text,key):
        if key.startswith('clarify:'):return super()._send(frame,recipient,text,key)
        from tulga.runtime.unified.agent import HybridAgent
        agent=HybridAgent(self.runtime,self.planner,self.ROOT,budget=40,allowed_actions=['send_message'])
        agent.state['task_frames'].setdefault(frame,frame)
        agent._consume();ctx=agent.context(frame,'action_selection')
        ctx['request']={'recipient':recipient,'idempotency_key':key,'purpose':text}
        decision=self.planner.select_action(ctx)
        if isinstance(decision,dict):
            from tulga.runtime.unified.planner import Decision
            decision=Decision.model_validate(decision)
        if decision.kind=='request_clarification':
            agent.execute_decision(frame,decision,charge=False)
            raise RuntimeError('planner requested clarification: '+decision.question)
        if decision.kind!='execute_action' or decision.name!='send_message':raise ValueError('meeting message step requires send_message or clarification')
        args=decision.arguments
        if args.get('recipient')!=recipient or args.get('key')!=key:raise ValueError('recipient or message identity mismatch')
        if not isinstance(args.get('text'),str) or not args['text'].strip():raise ValueError('message text required')
        return agent.execute_decision(frame,decision,charge=False)
