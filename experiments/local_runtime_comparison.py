"""Local-only fixed-context comparison using captured TULGA runtime prompts."""
import argparse,hashlib,json,os,re,socket,time
from pathlib import Path
socket.socket.connect=lambda *a,**k:(_ for _ in ()).throw(RuntimeError('network disabled'))
socket.socket.connect_ex=socket.socket.connect
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',TOKENIZERS_PARALLELISM='false')
import torch
from transformers import AutoTokenizer,AutoModelForCausalLM
from experiments.local_decision_evaluation import score

def main():
 p=argparse.ArgumentParser();p.add_argument('--output',required=True);a=p.parse_args();out=Path(a.output)
 if out.exists():raise ValueError('refuse overwrite')
 cases=json.loads(Path('experiments/local_decision_cases.json').read_text())['cases'];contexts={x['case']:x for x in json.loads(Path('results/local_decision_evaluation_20261205/runtime_contexts.json').read_text())}
 root=Path.home()/'.cache/huggingface/hub/models--Qwen--Qwen3-0.6B/snapshots';found=sorted(x for x in root.iterdir() if (x/'config.json').is_file() and (x/'tokenizer.json').is_file() and list(x.glob('*.safetensors')))
 if len(found)!=1:raise ValueError('expected one local checkpoint')
 tok=AutoTokenizer.from_pretrained(found[0],local_files_only=True);model=AutoModelForCausalLM.from_pretrained(found[0],dtype=torch.float16,device_map='cuda:0',local_files_only=True,low_cpu_mem_usage=True);model.eval();records=[]
 for case in cases:
  ctx=contexts[case['id']]
  for condition in ('L0','L1','L2','L3'):
   if condition=='L0':
    types={'str':'string','int':'integer','list':'array','json':['object','array','string','number','boolean','null']}
    native=[]
    for action in ctx['actions']:
     props={k:{'type':types[v],**({'items':{}} if v=='list' else {})} for k,v in action['inputs'].items()}
     native.append({'type':'function','function':{'name':action['name'],'description':action['description'],'parameters':{'type':'object','properties':props,'required':list(props),'additionalProperties':False}}})
    messages=[{'role':'system','content':'Use only supplied evidence and choose an authorized available tool. Do not invent facts.'},{'role':'user','content':json.dumps({'goal':case['goal'],'evidence':case['evidence']},ensure_ascii=False)}]
    prompt=tok.apply_chat_template(messages,tools=native,tokenize=False,add_generation_prompt=True,enable_thinking=False)
   else:
    value=ctx[{'L1':'reactive','L2':'simplified','L3':'procedural'}[condition]]
    prompt=tok.apply_chat_template([{'role':'user','content':json.dumps(value,ensure_ascii=False)}],tokenize=False,add_generation_prompt=True,enable_thinking=False)
   inputs=tok(prompt,return_tensors='pt').to('cuda:0');start=time.monotonic()
   with torch.inference_mode():generated=model.generate(**inputs,max_new_tokens=160,do_sample=False,pad_token_id=tok.eos_token_id)
   tokens=generated[0][inputs['input_ids'].shape[1]:];text=tok.decode(tokens,skip_special_tokens=True)
   result=None
   if condition!='L3':
    if condition!='L0':
     try:
      obj=json.loads(re.sub(r'^```(?:json)?\s*|\s*```$','',text.strip()))
      if obj.get('kind')=='respond' and set(obj)=={'kind','text'}:text_for_score=json.dumps({'kind':'tool','name':'respond','arguments':{'text':obj['text']}})
      elif obj.get('kind')=='tool':text_for_score=text
      else:text_for_score='invalid'
     except (ValueError,AttributeError,TypeError):text_for_score='invalid'
    else:text_for_score=text
    result=score(case,condition,text_for_score)
   records.append({'case':case['id'],'split':case['split'],'condition':condition,'input_tokens':int(inputs['input_ids'].shape[1]),'output_tokens':int(len(tokens)),'elapsed_seconds':round(time.monotonic()-start,4),'response':text,'preliminary':result})
   print(case['id'],condition,'generated',flush=True)
 out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps({'model':'Qwen/Qwen3-0.6B','snapshot':found[0].name,'mode':'offline CUDA float16 greedy; no actions executed','max_new_tokens':160,'dataset_sha256':hashlib.sha256(Path('experiments/local_decision_cases.json').read_bytes()).hexdigest(),'contexts_sha256':hashlib.sha256(Path('results/local_decision_evaluation_20261205/runtime_contexts.json').read_bytes()).hexdigest(),'runner_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'records':records},indent=2,ensure_ascii=False));os.chmod(out,0o600)
if __name__=='__main__':main()
