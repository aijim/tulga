from dataclasses import dataclass
import json
import time
import urllib.request

@dataclass
class ModelResponse:
    text: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    latency_seconds: float = 0.0
    raw: dict | None = None

class OpenAICompatibleClient:
    """Works with OpenAI-compatible APIs and local servers; no provider SDK required."""
    def __init__(self, base_url, model, api_key='', timeout=120, temperature=0):
        self.base_url, self.model, self.api_key = base_url.rstrip('/'), model, api_key
        self.timeout, self.temperature = timeout, temperature

    def complete(self, prompt):
        body = {'model': self.model, 'messages': [{'role': 'user', 'content': prompt}], 'temperature': self.temperature}
        headers = {'Content-Type': 'application/json'}
        if self.api_key:
            headers['Authorization'] = 'Bearer ' + self.api_key
        request = urllib.request.Request(self.base_url + '/chat/completions', data=json.dumps(body).encode(), headers=headers)
        start = time.perf_counter()
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            result = json.load(response)
        usage = result.get('usage') or {}
        return ModelResponse(result['choices'][0]['message']['content'], usage.get('prompt_tokens'), usage.get('completion_tokens'), time.perf_counter() - start, result)

class OpenAIResponsesClient:
    """Responses API text client; retains usage including billed reasoning tokens."""
    def __init__(self,base_url,model,api_key='',reasoning_effort=None,timeout=180):
        self.base_url=base_url.rstrip('/');self.model=model;self.api_key=api_key
        self.reasoning_effort=reasoning_effort;self.timeout=timeout
    def complete(self,prompt):
        return self._complete_input(prompt)
    def complete_with_images(self,prompt,images):
        """Send controlled PNG bytes as image inputs; callers retain image provenance."""
        import base64
        if not 1 <= len(images) <= 4 or any(not isinstance(x, bytes) or len(x)>4_000_000 or not x.startswith(b'\x89PNG\r\n\x1a\n') for x in images):
            raise ValueError('one to four bounded PNG images required')
        content=[{'type':'input_text','text':prompt}]
        content.extend({'type':'input_image','image_url':'data:image/png;base64,'+base64.b64encode(x).decode('ascii'),'detail':'auto'} for x in images)
        return self._complete_input([{'role':'user','content':content}])
    def _complete_input(self,model_input):
        body={'model':self.model,'input':model_input}
        if self.reasoning_effort:body['reasoning']={'effort':self.reasoning_effort}
        headers={'Content-Type':'application/json'}
        if self.api_key:headers['Authorization']='Bearer '+self.api_key
        request=urllib.request.Request(self.base_url+'/responses',data=json.dumps(body).encode(),headers=headers)
        start=time.perf_counter()
        with urllib.request.urlopen(request,timeout=self.timeout) as response:result=json.load(response)
        if result.get('status')!='completed':raise ValueError('incomplete response: '+str(result.get('status')))
        content=''.join(part.get('text','') for item in result.get('output',[]) if item.get('type')=='message' for part in item.get('content',[]) if part.get('type')=='output_text')
        if not content:raise ValueError('response contains no output text')
        usage=result.get('usage') or {}
        return ModelResponse(content,usage.get('input_tokens'),usage.get('output_tokens'),time.perf_counter()-start,result)
