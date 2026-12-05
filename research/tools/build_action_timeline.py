"""Create a redacted event index from local evidence; no model or network calls."""
import csv,json,pathlib,re
FIELDS=['condition_record','evidence_file','section','index','event_type','action','argument_fields','correlation_id','error_present','result_bytes','input_tokens','output_tokens','reasoning_tokens']
SAFE=re.compile(r'^[A-Za-z0-9_./:-]{1,100}$')
def safe(x):
 s=str(x) if isinstance(x,(str,int)) else ''
 return s if SAFE.fullmatch(s) and '@' not in s else ''
def fields(d):
 if not isinstance(d,dict):return ''
 vals=[k for k in d if isinstance(k,str) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,40}',k)]
 return '|'.join(sorted(vals)[:30])
def parse_output(v):
 if isinstance(v,dict):return v
 if isinstance(v,str):
  try:return json.loads(v)
  except ValueError:return {}
 return {}
def emit(out,record,path,section,index,kind='',action='',arguments=None,corr='',error=False,size='',usage=None):
 u=usage if isinstance(usage,dict) else {};out.append({'condition_record':record,'evidence_file':str(path),'section':section,'index':str(index),'event_type':safe(kind),'action':safe(action),'argument_fields':fields(arguments),'correlation_id':safe(corr),'error_present':'yes' if error else '', 'result_bytes':size,'input_tokens':u.get('input_tokens',u.get('prompt_tokens','')),'output_tokens':u.get('output_tokens',u.get('completion_tokens','')),'reasoning_tokens':u.get('reasoning_tokens','')})
def process(path,record,out):
 try:d=json.loads(path.read_text())
 except (OSError,ValueError,UnicodeDecodeError,RecursionError):return
 if not isinstance(d,dict):return
 sim=d.get('simulation') if isinstance(d.get('simulation'),dict) else {}
 for i,m in enumerate(sim.get('messages') or []):
  if not isinstance(m,dict):continue
  role=m.get('role','');content=m.get('content');size=len(content.encode()) if isinstance(content,str) else ''
  if role=='assistant' and isinstance(m.get('tool_calls'),list):
   for j,call in enumerate(m['tool_calls']):
    if isinstance(call,dict):emit(out,record,path,'simulation.messages',str(i)+'.tool_calls.'+str(j),'tool_call',call.get('name',''),call.get('arguments'),call.get('id',''))
  else:emit(out,record,path,'simulation.messages',i,role,m.get('name',''),None,m.get('id',''),m.get('error',False),size)
 actions=d.get('actions')
 if isinstance(actions,list):
  for i,a in enumerate(actions):
   if isinstance(a,dict):emit(out,record,path,'actions',i,'action',a.get('name',''),a.get('arguments'),a.get('id',''),bool(a.get('error')))
 for key in ('calls','agent_calls','auxiliary_calls'):
  calls=d.get(key)
  if not isinstance(calls,list):continue
  for i,c in enumerate(calls):
   if not isinstance(c,dict):continue
   decision=parse_output(c.get('output'));args=decision.get('arguments') if isinstance(decision,dict) else None
   if isinstance(args,dict) and isinstance(args.get('arguments_json'),str):
    try:args=json.loads(args['arguments_json'])
    except ValueError:pass
   emit(out,record,path,key,i,c.get('purpose',c.get('kind','model_call')),decision.get('name','') if isinstance(decision,dict) else '',args,'',bool(c.get('error')),usage=c.get('usage'))
 snap=d.get('runtime_snapshot') if isinstance(d.get('runtime_snapshot'),dict) else {}
 for i,e in enumerate(snap.get('events') or []):
  if isinstance(e,dict):
   data=e.get('data') if isinstance(e.get('data'),dict) else {};emit(out,record,path,'runtime_snapshot.events',i,e.get('kind','event'),data.get('action',''),None,data.get('execution_id',''),bool(data.get('error')))
 flat=(snap.get('agent_state') or {}).get('__flat_reactive__',{}) if isinstance(snap.get('agent_state'),dict) else {}
 for frame,state in flat.items() if isinstance(flat,dict) else []:
  for i,c in enumerate(state.get('traces',[])):
   if not isinstance(c,dict):continue
   dec=parse_output(c.get('output'));args=dec.get('arguments') if isinstance(dec,dict) else None
   if isinstance(args,dict) and isinstance(args.get('arguments_json'),str):
    try:args=json.loads(args['arguments_json'])
    except ValueError:pass
   emit(out,record,path,'runtime_snapshot.flat_traces.'+safe(frame),i,c.get('purpose','model_call'),dec.get('name','') if isinstance(dec,dict) else '',args,'',bool(c.get('error')),usage=c.get('usage'))
 if path.name=='run.json' and d.get('scenario'):
  scenario=safe(d.get('scenario'));sub=path.parent/'trajectories'/scenario/'execution_context.json'
  if sub.exists():
   try:db=json.loads(sub.read_text())['_dbs']['SANDBOX']
   except (ValueError,KeyError,OSError):db=[]
   for i,m in enumerate(db):
    if isinstance(m,dict):
     content=m.get('content');emit(out,record,sub,'sandbox_messages',i,str(m.get('sender',''))+'-'+str(m.get('recipient','')),m.get('openai_function_name',''),None,m.get('openai_tool_call_id',''),bool(m.get('tool_call_exception')),len(content.encode()) if isinstance(content,str) else '')

out=[];seen=set()
for row in csv.DictReader(open('research/task_failure_matrix.csv')):
 record=row['supporting_log_reference'];path=pathlib.Path(record.split('#',1)[0].split(';',1)[0])
 if path.name=='evaluation.json':paths=[path.parent/x for x in ('trace.json','start.json','resume.json') if (path.parent/x).exists()]
 else:paths=[path]
 for p in paths:
  key=(record,str(p))
  if key in seen or not p.is_file():continue
  seen.add(key);process(p,record,out)
with open('research/action_timeline.csv','w',newline='') as f:w=csv.DictWriter(f,fieldnames=FIELDS);w.writeheader();w.writerows(out)
print('Timeline events:',len(out),'source record/file pairs:',len(seen))
