"""AST interpreter for JSON-like values; not an OS/process security boundary."""
import ast,copy,json,keyword,operator,re,math

class UnsafeCode(ValueError):pass

def _safe(value,depth=0):
 if depth>30:raise UnsafeCode('value nesting limit')
 if value is None or type(value) in (bool,int,float,str):
  if type(value) is float and not math.isfinite(value):raise UnsafeCode('non-finite number')
  if isinstance(value,str) and len(value)>100000:raise UnsafeCode('string limit')
  if type(value) is int and value.bit_length()>256:raise UnsafeCode('integer limit')
  return value
 if type(value) is list:
  if len(value)>5000:raise UnsafeCode('list limit')
  return [_safe(x,depth+1) for x in value]
 if type(value) is dict:
  if len(value)>5000 or any(type(k) is not str for k in value):raise UnsafeCode('invalid object')
  return {k:_safe(v,depth+1) for k,v in value.items()}
 raise UnsafeCode('only JSON values are allowed')

def aliases(bindings):
 result={};used=set()
 for i,b in enumerate(bindings):
  name=re.sub(r'\W+','_',b.get('id','binding_'+str(i))).strip('_') or 'binding'
  if name[0].isdigit():name='b_'+name
  if keyword.iskeyword(name) or name.startswith('_'):name='b_'+name
  base=name;n=2
  while name in used:name=base+'_'+str(n);n+=1
  used.add(name);result[name]=b
 return result

def render_context(goal,constraints,bindings,actions):
 lines=['# Task goal and constraints','goal: str = '+repr(goal),'constraints: list[str] = '+repr(constraints),'',' # Bindings'.strip()]
 for name,b in aliases(bindings).items():
  desc=str(b.get('meaning') or b.get('name') or '').replace('\n',' ').replace('\r',' ')
  value=_safe(b['value']);typ={dict:'dict',list:'list',str:'str',int:'int',float:'float',bool:'bool',type(None):'None'}.get(type(value),'object')
  lines.extend(['# '+desc,name+': '+typ+' = '+repr(value)])
 lines.extend(['','# Available actions (signatures only)'])
 for name,args in actions.items():
  if not name.isidentifier() or keyword.iskeyword(name):raise ValueError('invalid action name')
  lines.append('def '+name+'('+', '.join(k+': object' for k in args)+') -> object: ...')
 return '\n'.join(lines)

class Interpreter:
 def __init__(self,variables,capabilities=None,max_steps=3000,max_items=5000):
  self.env={k:_safe(copy.deepcopy(v)) for k,v in variables.items()};self.caps=capabilities or {};self.steps=0;self.max_steps=max_steps;self.max_items=max_items;self.assignments={};self.sources={}
 def tick(self):
  self.steps+=1
  if self.steps>self.max_steps:raise UnsafeCode('step budget exceeded')
 def evaluate(self,code):
  if not isinstance(code,str) or len(code)>12000:raise UnsafeCode('code size limit')
  try:tree=ast.parse(code,mode='exec')
  except SyntaxError as e:raise UnsafeCode('invalid syntax') from e
  if sum(1 for _ in ast.walk(tree))>600:raise UnsafeCode('AST size limit')
  self.block(tree.body);return copy.deepcopy(self.env)
 def block(self,stmts):
  for stmt in stmts:
   self.tick()
   if isinstance(stmt,ast.Assign) and len(stmt.targets)==1 and isinstance(stmt.targets[0],ast.Name):
    name=stmt.targets[0].id
    if name.startswith('_') or name in self.caps or name in {'len','sum','min','max'}:raise UnsafeCode('reserved assignment')
    value=_safe(self.expr(stmt.value));self.env[name]=value;self.assignments[name]=copy.deepcopy(value);self.sources[name]=ast.unparse(stmt.value)
   elif isinstance(stmt,ast.Expr):self.expr(stmt.value)
   elif isinstance(stmt,ast.If):self.block(stmt.body if self.expr(stmt.test) else stmt.orelse)
   else:raise UnsafeCode('unsupported statement')
 def expr(self,n,local=None):
  self.tick();local=local or {}
  if isinstance(n,ast.IfExp):return self.expr(n.body if self.expr(n.test,local) else n.orelse,local)
  if isinstance(n,ast.JoinedStr):
   parts=[]
   for part in n.values:
    if isinstance(part,ast.Constant) and isinstance(part.value,str):parts.append(part.value)
    elif isinstance(part,ast.FormattedValue) and part.format_spec is None and part.conversion in (-1,115,114):
     value=self.expr(part.value,local)
     if value is not None and type(value) not in (str,int,float,bool):raise UnsafeCode('invalid formatted value')
     parts.append(repr(value) if part.conversion==114 else str(value))
    else:raise UnsafeCode('unsupported formatted string')
   return _safe(''.join(parts))
  if isinstance(n,ast.Constant):return _safe(n.value)
  if isinstance(n,ast.Name):
   if n.id.startswith('_'):raise UnsafeCode('private name')
   if n.id in local:return local[n.id]
   if n.id in self.env:return self.env[n.id]
   raise UnsafeCode('unknown variable: '+n.id)
  if isinstance(n,ast.List):return [self.expr(x,local) for x in n.elts]
  if isinstance(n,ast.Tuple):return [self.expr(x,local) for x in n.elts]
  if isinstance(n,ast.Dict):return _safe({self.expr(k,local):self.expr(v,local) for k,v in zip(n.keys,n.values)})
  if isinstance(n,ast.Subscript):
   obj=self.expr(n.value,local);key=self.expr(n.slice,local)
   if type(obj) not in (dict,list) or type(key) not in (str,int):raise UnsafeCode('invalid subscript')
   try:return obj[key]
   except (KeyError,IndexError,TypeError) as e:raise UnsafeCode('missing field') from e
  if isinstance(n,ast.Attribute):
   if n.attr.startswith('_'):raise UnsafeCode('private attribute')
   obj=self.expr(n.value,local)
   if type(obj) is not dict or n.attr not in obj:raise UnsafeCode('attribute is not a visible object field')
   return obj[n.attr]
  if isinstance(n,ast.BinOp):
   op={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv,ast.FloorDiv:operator.floordiv,ast.Mod:operator.mod}.get(type(n.op))
   if not op:raise UnsafeCode('unsupported operator')
   a=self.expr(n.left,local);b=self.expr(n.right,local)
   if type(a) not in (int,float) or type(b) not in (int,float):raise UnsafeCode('arithmetic requires numbers')
   return _safe(op(a,b))
  if isinstance(n,ast.UnaryOp):
   v=self.expr(n.operand,local)
   if isinstance(n.op,ast.Not):return not v
   if isinstance(n.op,ast.USub) and type(v) in (int,float):return _safe(-v)
   raise UnsafeCode('unsupported unary operation')
  if isinstance(n,ast.Compare):
   left=self.expr(n.left,local)
   for op,part in zip(n.ops,n.comparators):
    right=self.expr(part,local);fn={ast.Eq:operator.eq,ast.NotEq:operator.ne,ast.Lt:operator.lt,ast.LtE:operator.le,ast.Gt:operator.gt,ast.GtE:operator.ge,ast.In:lambda a,b:a in b,ast.NotIn:lambda a,b:a not in b}.get(type(op))
    if not fn:raise UnsafeCode('unsupported comparison')
    if not fn(left,right):return False
    left=right
   return True
  if isinstance(n,ast.BoolOp):
   vals=n.values
   if isinstance(n.op,ast.And):return all(self.expr(x,local) for x in vals)
   if isinstance(n.op,ast.Or):return any(self.expr(x,local) for x in vals)
   raise UnsafeCode('unsupported boolean')
  if isinstance(n,(ast.ListComp,ast.GeneratorExp)):
   if len(n.generators)!=1:raise UnsafeCode('nested comprehensions unsupported')
   gen=n.generators[0]
   if gen.is_async or not isinstance(gen.target,ast.Name) or gen.target.id.startswith('_'):raise UnsafeCode('invalid comprehension')
   values=self.expr(gen.iter,local)
   if type(values) is not list or len(values)>self.max_items:raise UnsafeCode('comprehension needs bounded list')
   result=[]
   for v in values:
    self.tick();scope={**local,gen.target.id:v}
    if all(self.expr(cond,scope) for cond in gen.ifs):result.append(self.expr(n.elt,scope))
   return _safe(result)
  if isinstance(n,ast.Call):
   if isinstance(n.func,ast.Attribute) and n.func.attr=='values' and not n.args and not n.keywords:
    obj=self.expr(n.func.value,local)
    if type(obj) is not dict:raise UnsafeCode('values needs object')
    return list(obj.values())
   if not isinstance(n.func,ast.Name) or any(k.arg is None for k in n.keywords):raise UnsafeCode('only named calls allowed')
   name=n.func.id;args=[self.expr(x,local) for x in n.args];kwargs={k.arg:self.expr(k.value,local) for k in n.keywords}
   if name in ('len','sum','min','max'):
    if kwargs or len(args)!=1 or type(args[0]) not in (list,dict):raise UnsafeCode('invalid builtin argument')
    if name=='len':return len(args[0])
    if type(args[0]) is not list or any(type(x) not in (int,float) for x in args[0]):raise UnsafeCode('numeric list required')
    return _safe({'sum':sum,'min':min,'max':max}[name](args[0]))
   if name not in self.caps:raise UnsafeCode('unregistered capability')
   return _safe(self.caps[name](*args,**kwargs))
  raise UnsafeCode('unsupported syntax: '+type(n).__name__)

def commit_assignments(runtime,frame,interpreter,prefix,binding_sources=None):
 """Only creates new local bindings; no writes to existing state."""
 specs=[]
 for name,value in interpreter.assignments.items():
  bid=prefix+':'+name
  if bid in runtime.store._bindings or bid in runtime.store._archived:raise ValueError('binding already exists')
  _safe(value);specs.append((bid,name,value))
 for bid,name,value in specs:
  value_type={str:'str',int:'int',float:'number',bool:'bool',dict:'dict',list:'list',type(None):'json'}[type(value)]
  names={x.id for x in ast.walk(ast.parse(interpreter.sources[name],mode='eval')) if isinstance(x,ast.Name)}
  references=[binding_sources[n] for n in sorted(names) if n in (binding_sources or {})]
  runtime.create_binding(frame,{'id':bid,'name':name,'data_type':value_type});runtime.resolve_binding(frame,bid,value,{'source':'restricted_python','expression':interpreter.sources[name],'input_bindings':references})
 return [x[0] for x in specs]
