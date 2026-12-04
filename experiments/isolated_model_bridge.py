"""One model request for an isolated benchmark process; prompt via stdin only."""
import json,os,sys
from agent.model_client import OpenAIResponsesClient
from runtime.unified.redaction import redact

def main():
 try:
  prompt=sys.stdin.read();client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-6.2-sol',os.environ['OPENAI_API_KEY'],reasoning_effort='medium',timeout=120);r=client.complete(prompt)
  print(json.dumps({'text':r.text,'input_tokens':r.input_tokens,'output_tokens':r.output_tokens,'latency_seconds':r.latency_seconds,'raw':r.raw},ensure_ascii=False))
 except Exception as e:
  print(json.dumps({'error':redact(f'{type(e).__name__}: {e}')}));sys.exit(1)
if __name__=='__main__':main()
