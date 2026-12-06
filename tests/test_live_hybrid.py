"""Opt-in paid model integration tests: RUN_MODEL_TESTS=1 and OPENAI_API_KEY required."""
import os,tempfile,unittest
from pathlib import Path
from tulga.agent.model_client import OpenAICompatibleClient
from tulga.runtime.unified.planner import LLMPlanner
from tulga.workflows.meeting_feedback import SimulatedMessenger
from tulga.workflows.neural_meeting import NeuralMeetingFeedback

@unittest.skipUnless(os.environ.get('RUN_MODEL_TESTS')=='1' and os.environ.get('OPENAI_API_KEY'),'set RUN_MODEL_TESTS=1 and OPENAI_API_KEY for paid model tests')
class LiveHybridTests(unittest.TestCase):
 def test_natural_meeting_observations(self):
  client=OpenAICompatibleClient(os.environ.get('OPENAI_BASE_URL','https://api.openai.com/v1'),os.environ.get('HYBRID_MODEL','gpt-4.1-mini'),os.environ['OPENAI_API_KEY']);planner=LLMPlanner(client)
  with tempfile.TemporaryDirectory() as d:
   w=NeuralMeetingFeedback.create(SimulatedMessenger(),'2027-02-10T00:00:00+00:00',Path(d)/'report.xlsx',planner);now='2027-02-01T00:00:00+00:00';w.advance(now)
   self.assertEqual(w.observe_natural({'id':'a','sender':'Mary','text':'John and Alice attended. Bob joined halfway. David was invited but did not attend.'},now),'attendees_updated')
   self.assertEqual(set(w._attendees()),{'John','Alice','Bob'});w.advance(now)
   self.assertEqual(w.observe_natural({'id':'b','sender':'John','text':'Four out of five. The talk was useful but the Q&A was too short.'},now),'feedback_recorded')
   self.assertEqual(w.runtime.retrieve_binding('meeting',w._response_id(w._frame_for('John'))).value['score'],4)
