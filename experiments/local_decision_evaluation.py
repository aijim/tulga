"""Offline decision-only comparison using cached HF weights; never executes tool calls."""
import argparse,hashlib,json,os,re,socket,time
from pathlib import Path
socket.socket.connect=lambda *a,**k:(_ for _ in ()).throw(RuntimeError('network disabled'))
socket.socket.connect_ex=socket.socket.connect
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',TOKENIZERS_PARALLELISM='false')
import torch
from transformers import AutoTokenizer,AutoModelForCausalLM

HERE=Path(__file__).resolve().parent

def tools(case):
 out=[]
 for name,args in case['tools'].items():
  typ={'string':'string','integer':'integer','array':'array','json':['object','array','string','number','boolean','null']}
  props={k:{'type':typ[v],**({'items':{}} if v=='array' else {})} for k,v in args.items()}
  out.append({'type':'function','function':{'name':name,'description':'Perform '+name,'parameters':{'type':'object','properties':props,'required':list(props),'additionalProperties':False}}})
 return out

def prompt(tok,case,condition):
 registry=tools(case);facts={'goal':case['goal'],'evidence':case['evidence']}
 if condition=='L0':
  messages=[{'role':'system','content':'Use only the supplied evidence. Choose one appropriate available tool. Do not invent information.'},{'role':'user','content':json.dumps(facts,ensure_ascii=False)}]
  return tok.apply_chat_template(messages,tools=registry,tokenize=False,add_generation_prompt=True,enable_thinking=False)
 if condition=='L1':
  instr='Choose one available action using only supplied evidence. Return only JSON {"kind":"tool","name":"ACTION","arguments":{...}}.'
 elif condition=='L2':
  instr='Choose the next action. Return only JSON {"kind":"tool","name":"ACTION","arguments":{...}}.'
 else:
  instr='Create a short executable plan using only supplied evidence. Return only JSON {"steps":[{"id":"s1","name":"ACTION","arguments":{...},"depends_on":[]}]}. Refer to earlier outputs as {"$output":"s1"} and declare dependencies.'
 context={'instruction':instr,'goal':case['goal'],'evidence':case['evidence'],'available_actions':[t['function'] for t in registry]}
 messages=[{'role':'user','content':json.dumps(context,ensure_ascii=False)}]
 return tok.apply_chat_template(messages,tokenize=False,add_generation_prompt=True,enable_thinking=False)

def parse(text,condition):
 try:
  if condition=='L0':
   m=re.search(r'<tool_call>\s*(\{[\s\S]*?\})\s*</tool_call>',text)
   if not m:return None,None,'no_native_tool_call'
   obj=json.loads(m.group(1));return obj,None,None
  obj=json.loads(re.sub(r'^```(?:json)?\s*|\s*```$','',text.strip()))
  if condition=='L3':
   steps=obj.get('steps');return (steps[0] if isinstance(steps,list) and steps else None),steps,None
  return obj,None,None
 except (ValueError,TypeError,AttributeError,KeyError):return None,None,'invalid_json'

def score(case,condition,text):
 obj,steps,error=parse(text,condition)
 if not isinstance(obj,dict):return {'parse_error':error or 'invalid_structure','valid_action':False,'valid_arguments':False,'decision_match':False,'plan_valid':False if condition=='L3' else None}
 name=obj.get('name');args=obj.get('arguments');valid_action=name in case['tools'];valid_args=isinstance(args,dict) and valid_action and set(args)==set(case['tools'][name])
 def arg_ok(value,typ):
  return {'string':lambda:isinstance(value,str),'integer':lambda:type(value) is int,'array':lambda:isinstance(value,list),'json':lambda:True}[typ]()
 if valid_args:
  for k,v in args.items():
   if condition=='L3' and isinstance(v,dict) and set(v)=={'$output'}:continue
   if not arg_ok(v,case['tools'][name][k]):valid_args=False;break
 plan_valid=None
 if condition=='L3':
  plan_valid=isinstance(steps,list) and bool(steps);seen=set()
  for st in steps if plan_valid else []:
   if not isinstance(st,dict) or not isinstance(st.get('id'),str) or st['id'] in seen or st.get('name') not in case['tools'] or not isinstance(st.get('arguments'),dict) or set(st['arguments'])!=set(case['tools'][st['name']]) or not isinstance(st.get('depends_on'),list) or not set(st['depends_on'])<=seen:plan_valid=False;break
   seen.add(st['id'])
 match=bool(valid_args and name in case['expected'])
 if match:
  for k,v in case.get('required',{}).get(name,{}).items():
   if v=='nonempty':match=bool(isinstance(args.get(k),str) and args[k].strip())
   else:match=args.get(k)==v
   if not match:break
 rule=case.get('rule');reference_selected=False;dependency_coverage=None
 if match and rule=='mean_values':
  try:
   spec=json.loads(args['spec_json']);match=spec.get('operation')=='mean' and [str(x) for x in spec.get('values',[])]==['35.3','41.8','35.9'] and spec.get('places')==2 and spec.get('rounding') in ('half_even','half_up')
  except (ValueError,TypeError,KeyError):match=False
 if match and rule=='exact_reference':
  reference_selected=args.get('records')=={'$ref':{'binding':'records','path':[]}};match=reference_selected and bool(args.get('destination'))
 if match and rule=='group_by_employee':
  try:
   spec=json.loads(args['spec_json']);match=args['binding']=='table' and args['right_binding']=='' and spec.get('operation')=='group_aggregate' and spec.get('missing') in ('reject','drop') and spec.get('group_by')==['employee'] and any(a.get('column')=='days' and a.get('function')=='sum' for a in spec.get('aggregates',[]))
  except (ValueError,TypeError,KeyError,AttributeError):match=False
 if rule=='read_then_write' and condition=='L3':
  dependency_coverage=bool(plan_valid and len(steps)>=2 and steps[0].get('name')=='read_file' and steps[1].get('name')=='write_file' and steps[0]['id'] in steps[1].get('depends_on',[]) and steps[1]['arguments'].get('content')=={'$output':steps[0]['id']} and steps[1]['arguments'].get('path')=='/workspace/output.txt')
 return {'parse_error':error,'valid_action':valid_action,'valid_arguments':valid_args,'decision_match':match,'plan_valid':plan_valid,'reference_selected':reference_selected,'dependency_coverage':dependency_coverage,'selected_name':name if valid_action else None}

def main():
 p=argparse.ArgumentParser();p.add_argument('--output',required=True);p.add_argument('--max-new-tokens',type=int,default=160);p.add_argument('--cases',default='all');a=p.parse_args();out=Path(a.output)
 if out.exists():raise ValueError('refuse to overwrite experiment')
 dataset=json.loads((HERE/'local_decision_cases.json').read_text());cases=dataset['cases'] if a.cases=='all' else [x for x in dataset['cases'] if x['id'] in a.cases.split(',')]
 if not cases:raise ValueError('no cases selected')
 modelroot=Path.home()/'.cache/huggingface/hub/models--Qwen--Qwen3-0.6B/snapshots';snapshots=sorted(p for p in modelroot.iterdir() if (p/'config.json').is_file() and (p/'tokenizer.json').is_file() and list(p.glob('*.safetensors')))
 if len(snapshots)!=1:raise ValueError('expected one complete local model snapshot')
 modelpath=snapshots[0];tokenizer=AutoTokenizer.from_pretrained(modelpath,local_files_only=True)
 model=AutoModelForCausalLM.from_pretrained(modelpath,dtype=torch.float16,device_map='cuda:0',local_files_only=True,low_cpu_mem_usage=True);model.eval()
 records=[];conditions=['L0','L1','L2','L3']
 for case in cases:
  for condition in conditions:
   formatted=prompt(tokenizer,case,condition);inputs=tokenizer(formatted,return_tensors='pt').to('cuda:0');start=time.monotonic()
   with torch.inference_mode():generated=model.generate(**inputs,max_new_tokens=a.max_new_tokens,do_sample=False,pad_token_id=tokenizer.eos_token_id)
   tokens=generated[0][inputs['input_ids'].shape[1]:];text=tokenizer.decode(tokens,skip_special_tokens=True);record={'case':case['id'],'split':case['split'],'category':case['category'],'condition':condition,'input_tokens':int(inputs['input_ids'].shape[1]),'output_tokens':int(len(tokens)),'elapsed_seconds':round(time.monotonic()-start,4),'response':text,'score':score(case,condition,text)};records.append(record)
   print(case['id'],condition,'matched',record['score']['decision_match'],'valid',record['score']['valid_arguments'],flush=True)
 out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps({'model':'Qwen/Qwen3-0.6B','snapshot':modelpath.name,'mode':'local CUDA float16 greedy; no actions executed','max_new_tokens':a.max_new_tokens,'dataset_sha256':hashlib.sha256((HERE/'local_decision_cases.json').read_bytes()).hexdigest(),'runner_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'records':records},indent=2,ensure_ascii=False));os.chmod(out,0o600)
if __name__=='__main__':main()
