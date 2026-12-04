"""Official ToolSandbox role with a Responses transport; evaluator unchanged."""
import json,subprocess,time,sys
from pathlib import Path
from openai.types.chat import ChatCompletion
import experiments.cross_toolsandbox_pilot as pilot
from runtime.unified.redaction import redact

class ResponsesOfficialAgent(pilot.OfficialAgent):
 def model_inference(self,*args,**kwargs):
  payload={'messages':kwargs['openai_messages'],'tools':list(kwargs['openai_tools'])};start=time.monotonic()
  p=subprocess.run(['/home/shui/OCHS4/.venv/bin/python','-m','experiments.toolsandbox_responses_bridge'],input=json.dumps(payload),text=True,capture_output=True,timeout=180,cwd='/home/shui/OCHS4')
  if p.returncode:raise RuntimeError('Responses bridge failed: '+redact(p.stderr[-1000:]))
  result=json.loads(p.stdout);self.calls.append({'usage':result.get('usage'),'latency_seconds':time.monotonic()-start,'prompt':redact(payload)})
  message={'role':'assistant','content':result['text'] or None,'tool_calls':result['calls'] or None}
  return ChatCompletion.model_validate({'id':'responses-bridge','object':'chat.completion','created':0,'model':'gpt-6.2-sol','choices':[{'index':0,'message':message,'finish_reason':'tool_calls' if result['calls'] else 'stop'}]})

pilot.OfficialAgent=ResponsesOfficialAgent
if __name__=='__main__':
 pilot.main()
 out=Path(sys.argv[sys.argv.index('--output')+1])/'run.json'
 data=json.loads(out.read_text());data['reasoning_effort']='medium';data['agent_transport']='Responses API bridge; official role and evaluator unchanged';data['warning']='Transport changes chat to Responses; compare with T1 cautiously.'
 out.write_text(json.dumps(data,ensure_ascii=False,indent=2,default=str))
