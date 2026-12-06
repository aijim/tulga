"""Experimental A4: restricted Python proposals yield one τ² native interaction."""
import ast,json,re,uuid
from decimal import Decimal,ROUND_HALF_EVEN
from tau2.data_model.message import AssistantMessage,UserMessage,ToolMessage,MultiToolMessage,ToolCall
from tulga.adapters.tau2.skill_agent import SkillTauAgent
from tulga.runtime.python_interface.core import Interpreter,UnsafeCode,commit_assignments,_safe
from tulga.runtime.unified.skills import SkillExecutor

def cents(value):
 if type(value) not in (str,int,float):raise UnsafeCode('cents requires a number or decimal string')
 if len(str(value))>100:raise UnsafeCode('amount size limit')
 d=Decimal(str(value))*100
 if not d.is_finite() or d!=d.to_integral_value():raise UnsafeCode('amount must have at most two decimal places')
 result=int(d)
 if result.bit_length()>256:raise UnsafeCode('amount magnitude limit')
 return result

def mask_identifiers(value,key=''):
 if isinstance(value,dict):return {k:mask_identifiers(v,k) for k,v in value.items()}
 if isinstance(value,list):return [mask_identifiers(v,key) for v in value]
 if isinstance(value,str) and (key.lower().endswith('id') or key.lower().endswith('ids')):return '<opaque identifier>'
 return value

def binding_variables(bindings):
 result={};mapping={}
 for b in bindings:
  base=re.sub(r'[^a-zA-Z0-9]+','_',b.get('name','result')).strip('_').lower() or 'value'
  if base[0].isdigit():base='value_'+base
  base=base[:50];name=base;i=2
  while name in result:name=base+'_'+str(i);i+=1
  result[name]=b['value'];mapping[name]=b['id']
 return result,mapping

def render_objects(bindings):
 values,mapping=binding_variables(bindings);lines=[]
 for name,value in values.items():
  typ={dict:'dict',list:'list',str:'str',int:'int',float:'float',bool:'bool',type(None):'None'}.get(type(value),'object');lines.append(f'# Runtime binding {mapping[name]}\n{name}: {typ} = {mask_identifiers(value)!r}')
 return '\n'.join(lines),values,mapping

class ExactInterpreter(Interpreter):
 def expr(self,n,local=None):
  if isinstance(n,ast.BinOp):
   # Reuse the base evaluator but reject floating arithmetic; money must use integer cents.
   a=self.expr(n.left,local);b=self.expr(n.right,local)
   if type(a) is float or type(b) is float:raise UnsafeCode('convert monetary floats with cents() before arithmetic')
   if type(a) is not int or type(b) is not int:raise UnsafeCode('numeric operands required')
   import operator
   fn={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.FloorDiv:operator.floordiv,ast.Mod:operator.mod}.get(type(n.op))
   if fn is None:raise UnsafeCode('only exact integer arithmetic supported')
   return _safe(fn(a,b))
  if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='sum':
   if len(n.args)!=1 or n.keywords:raise UnsafeCode('invalid sum')
   values=self.expr(n.args[0],local)
   if type(values) is not list or any(type(x) is not int for x in values):raise UnsafeCode('sum requires integer values; use cents() for money')
   return _safe(sum(values))
  return super().expr(n,local)

class PythonTauAgent(SkillTauAgent):
 def __init__(self,tools,domain_policy,client):super().__init__(tools,domain_policy,client);self.program_log=[]
 def generate_next_message(self,message,state):
  executor=SkillExecutor(state.runtime,self.planner);messages=message.tool_messages if isinstance(message,MultiToolMessage) else [message]
  for m in messages:
   item=m.model_dump(mode='json',exclude_none=True,exclude={'usage','cost','timestamp','raw_data'})
   if isinstance(m,ToolMessage):
    executor.receive_delegated(m.id,m.content,bool(m.error))
    if not m.error:item['content']='Tool result is stored in runtime bindings.'
   elif isinstance(m,UserMessage):state.runtime.receive_observation({'id':'user_'+str(len(state.history)),'content':m.content})
   state.history.append(item)
  bindings=state.runtime.build_context('tau','python_action')['bindings'];object_view,values,mapping=render_objects(bindings)
  data={'instruction':'Write only restricted Python. Use named binding variables to access observed structured results. Strings shown as <opaque identifier> are hidden values: access the field, never reproduce the placeholder. Data objects are dicts; use bracket or attribute access; dictionary .values() is supported. Assign local variables, bounded comprehensions, len, sum and cents(amount) are available; use cents for currency and integer arithmetic. Finish with exactly one direct native tool call with keyword arguments, or respond(text="..."). Do not import, define functions, use loops or methods other than .values(). Tool calls must be the final statement, not nested.', 'policy':self.domain_policy,'native_actions':[t.openai_schema for t in self.tools],'python_bindings':object_view,'visible_interactions':state.history}
  call_count=len(self.calls)
  try:
   reply=self.client.complete(json.dumps(data,ensure_ascii=False,default=str));self.calls.append({'kind':'decision','usage':{'prompt_tokens':reply.input_tokens,'completion_tokens':reply.output_tokens},'reasoning_tokens':((reply.raw or {}).get('usage',{}).get('output_tokens_details') or {}).get('reasoning_tokens'),'latency':reply.latency_seconds,'prompt':data,'output':reply.text,'cost':None})
   code=reply.text.strip()
   if code.startswith('```'):code=code.split('\n',1)[1].rsplit('```',1)[0]
   tree=ast.parse(code);names={t.name for t in self.tools}|{'respond'};external=[x for x in ast.walk(tree) if isinstance(x,ast.Call) and isinstance(x.func,ast.Name) and x.func.id in names]
   if len(external)!=1 or not tree.body:raise UnsafeCode('exactly one interaction required')
   last=tree.body[-1];last_expr=last.value if isinstance(last,(ast.Assign,ast.Expr)) else None
   if last_expr is not external[0]:raise UnsafeCode('external call must be the final direct statement')
   captured=[]
   def make(name):
    def capture(*args,**kwargs):
     if args:raise UnsafeCode('native actions require keyword arguments')
     captured.append((name,kwargs));return {'pending':True}
    return capture
   caps={n:make(n) for n in names};caps['cents']=cents;machine=ExactInterpreter(values,caps);machine.evaluate(code);name,args=captured[0]
   if '<opaque identifier>' in json.dumps(args,ensure_ascii=False):raise ValueError('opaque placeholder cannot be used as an argument')
   if isinstance(last,ast.Assign):machine.assignments.pop(last.targets[0].id,None);machine.sources.pop(last.targets[0].id,None)
   if name=='respond':
    if set(args)!={'text'} or not isinstance(args['text'],str):raise ValueError('respond requires text')
    commit_assignments(state.runtime,'tau',machine,'python_'+uuid.uuid4().hex,mapping)
    output=AssistantMessage.text(args['text'])
   else:
    tool=next(t for t in self.tools if t.name==name)
    def validate(a):
     if not isinstance(a,dict) or set(a)-set(tool.params.model_fields):raise ValueError('invalid arguments')
     return tool.params.model_validate(a,strict=True).model_dump(exclude_unset=True)
    validated=validate(args)
    commit_assignments(state.runtime,'tau',machine,'python_'+uuid.uuid4().hex,mapping)
    req=executor.delegate('tau',name,validated,lambda x:x)
    if isinstance(last,ast.Assign):state.runtime.store._bindings[req['id']+':result'].name=last.targets[0].id
    output=AssistantMessage.text('',tool_calls=[ToolCall(id=req['id'],name=name,arguments=validated,requestor='assistant')])
   used=sorted(set(x.id for x in ast.walk(tree) if isinstance(x,ast.Name) and x.id in values));self.program_log.append({'code':code,'status':'executed','binding_variables_used':used,'local_assignments':list(machine.assignments),'ast_steps':machine.steps,'interaction':name});state.history.append(output.model_dump(mode='json',exclude_none=True));return output,state
  except Exception as exc:
   self.errors.append(f'{type(exc).__name__}: {exc}');self.program_log.append({'code':locals().get('code'),'status':'rejected','error':f'{type(exc).__name__}: {exc}'})
   if len(self.calls)==call_count:self.calls.append({'kind':'decision','prompt':data,'usage':None,'cost':None,'error':str(exc)})
   return AssistantMessage.text('I cannot complete the request with the available information.'),state
