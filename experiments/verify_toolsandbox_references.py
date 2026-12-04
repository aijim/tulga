"""Replay ToolSandbox selected binding paths against official tool-call code."""
import ast,hashlib,json
from pathlib import Path

def parse_value(value):
 try:return json.loads(value)
 except (ValueError,TypeError):
  try:
   value=ast.literal_eval(value);encoded=json.dumps(value,allow_nan=False)
   return value if json.loads(encoded)==value else None
  except (ValueError,SyntaxError,TypeError):return value

def verify(root,scenario):
 root=Path(root);run=json.loads((root/'run.json').read_text());path=root/'trajectories'/scenario/'execution_context.json';db=json.loads(path.read_text())['_dbs']['SANDBOX'];sources={};calls={}
 for message in db:
  ident=message.get('openai_tool_call_id')
  if not ident:continue
  if message.get('sender')=='EXECUTION_ENVIRONMENT' and not message.get('tool_call_exception'):sources[ident]=parse_value(message.get('content'))
  elif message.get('sender')=='AGENT' and message.get('recipient')=='EXECUTION_ENVIRONMENT':
   try:call=ast.parse(message['content']).body[0];calls[ident]=ast.literal_eval(call.value)
   except (SyntaxError,ValueError,TypeError,AttributeError,IndexError):pass
 def hydrate(x):
  if isinstance(x,list):return [hydrate(v) for v in x]
  if isinstance(x,dict):
   if set(x)=={'$ref'}:
    ref=x['$ref'];value=sources[ref['binding'].split(':tool_result_',1)[1]]
    for part in ref['path']:value=value[part]
    return value
   return {k:hydrate(v) for k,v in x.items()}
  return x
 result={'selected_references':0,'verified_references':0,'verified_actions':0,'mismatches':0,'unverifiable':0}
 for trace in run.get('agent_calls',[]):
  for event in trace.get('delegation_events',[]):
   count=event.get('reference_count',0)
   if not count:continue
   result['selected_references']+=count
   try:
    original=json.loads(json.loads(trace['output'])['arguments']['arguments_json']);expected=hydrate(original);actual=calls[event['id']]
    digest=hashlib.sha256(json.dumps(actual,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    if expected==actual and digest==event['argument_sha256']:result['verified_actions']+=1;result['verified_references']+=count
    else:result['mismatches']+=1
   except (KeyError,IndexError,ValueError,TypeError):result['unverifiable']+=1
 return result
if __name__=='__main__':
 import sys
 print(json.dumps(verify(sys.argv[1],sys.argv[2])))
