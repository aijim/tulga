"""Optional semantic completion assessment; not a correctness oracle."""
import json
from tulga.runtime.unified.redaction import redact

class LLMSemanticVerifier:
    uses_model=True
    def __init__(self,client,max_context_chars=30000):
        self.client=client;self.max_context_chars=max_context_chars;self.traces=[]
    def verify(self,context):
        prompt={'instruction':'Assess whether the supplied evidence supports completion of the goal and constraints. Return JSON {"status":"supported|uncertain|rejected","reason":"..."}. Do not assume unseen facts or hidden evaluation criteria.','context':context}
        text=json.dumps(prompt,ensure_ascii=False,default=str)
        if len(text)>self.max_context_chars:raise ValueError('semantic verification context exceeds bound')
        response=self.client.complete(text)
        trace={'prompt':redact(prompt),'output':redact(response.text),'input_tokens':response.input_tokens,'output_tokens':response.output_tokens,'latency_seconds':response.latency_seconds,'reasoning_tokens':((response.raw or {}).get('usage',{}).get('output_tokens_details') or {}).get('reasoning_tokens'),'model':(response.raw or {}).get('model')};self.traces.append(trace)
        result=json.loads(response.text)
        if not isinstance(result,dict) or set(result)!={'status','reason'} or result['status'] not in ('supported','uncertain','rejected') or not isinstance(result['reason'],str):raise ValueError('invalid semantic assessment')
        return result
