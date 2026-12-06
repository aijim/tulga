"""Typed, side-effect-free compositional expressions. Money is explicit decimal text."""
from decimal import Decimal, InvalidOperation
from tulga.runtime.execution_binding.references import resolve_reference

def evaluate(expr,store):
    if expr is None or type(expr) in (bool,int,str):return expr
    if isinstance(expr,list):return [evaluate(x,store) for x in expr]
    if not isinstance(expr,dict):raise ValueError('invalid expression')
    if set(expr)=={'ref'}:return resolve_reference(store,expr['ref'])
    if set(expr)=={'decimal'}:
        try:
            v=Decimal(expr['decimal'])
            if not v.is_finite():raise ValueError('decimal must be finite')
            return v
        except (InvalidOperation,TypeError):raise ValueError('invalid decimal')
    if set(expr)!={'op','args'} or not isinstance(expr['args'],list):raise ValueError('expected op and args')
    op=expr['op'];args=[evaluate(a,store) for a in expr['args']]
    def arity(n):
        if len(args)!=n:raise ValueError('incorrect arity')
    def field(value,path):
        if not isinstance(path,list):raise TypeError('path must be a list')
        for k in path:
            if isinstance(value,dict) and isinstance(k,str) and k in value:value=value[k]
            elif isinstance(value,list) and type(k) is int and 0<=k<len(value):value=value[k]
            else:raise ValueError('invalid field path')
        return value
    def collection(value):
        if isinstance(value,dict):return list(value.values())
        if isinstance(value,list):return value
        raise TypeError('expected collection')
    def num(value):
        if type(value) is int:return Decimal(value)
        if type(value) is float:return Decimal(str(value))
        if isinstance(value,Decimal):return value
        raise TypeError('expected number')
    if op=='get_field':arity(2);return field(*args)
    if op=='select':arity(2);return [field(x,args[1]) for x in collection(args[0])]
    if op=='filter':arity(3);return [x for x in collection(args[0]) if type(field(x,args[1])) is type(args[2]) and field(x,args[1])==args[2]]
    if op=='count':arity(1);return len(collection(args[0]))
    if op=='sum':arity(1);return sum((num(x) for x in collection(args[0])),Decimal(0))
    if op in ('add','subtract','multiply','divide'):
        arity(2);a,b=map(num,args)
        if op=='add':return a+b
        if op=='subtract':return a-b
        if op=='multiply':return a*b
        if b==0:raise ValueError('division by zero')
        return a/b
    if op=='compare':
        arity(3);a,b,cmp=args
        if cmp not in ('eq','ne','lt','le','gt','ge'):raise ValueError('unknown comparison')
        import operator
        return {'eq':operator.eq,'ne':operator.ne,'lt':operator.lt,'le':operator.le,'gt':operator.gt,'ge':operator.ge}[cmp](a,b)
    raise ValueError('unknown operation: '+str(op))
