"""Descriptive Python context rendering. Rendered text is never executed."""
import keyword,pprint,re

def format_value(value):return pprint.pformat(value,width=100,sort_dicts=False,compact=False)
def render_runtime_context(context):
 lines=['# Descriptive runtime context; values are copied from tulga.runtime state.',f"goal: str = {format_value(context.get('goal'))}",f"purpose: str = {format_value(context.get('purpose'))}",f"constraints: list = {format_value(context.get('constraints',[]))}",f"active_task: dict = {format_value(context.get('active_task',{}))}",f"beliefs: dict = {format_value(context.get('beliefs',{}))}",f"active_history: list = {format_value(context.get('active_history',[]))}",f"available_actions: list = {format_value(context.get('available_actions',[]))}",'','# Bindings: names are display aliases; binding_ids contains authoritative IDs.']
 ids={};metadata={};used=set();reserved={'goal','purpose','constraints','active_task','beliefs','active_history','available_actions','binding_ids','binding_metadata','other_context'}
 for i,b in enumerate(context.get('bindings',[])):
  name=re.sub(r'[^a-zA-Z0-9_]+','_',str(b.get('name') or b.get('id') or 'binding')).strip('_').lower() or 'binding'
  if name[0].isdigit() or keyword.iskeyword(name) or name in reserved:name='binding_'+name
  base=name;n=2
  while name in used:name=base+'_'+str(n);n+=1
  used.add(name);ids[name]=b.get('id');metadata[name]={k:v for k,v in b.items() if k not in ('id','value')}
  desc=str(b.get('meaning') or b.get('name') or '').replace('\n',' ').replace('\r',' ')
  typ={'str':'str','string':'str','int':'int','integer':'int','float':'float','number':'float','bool':'bool','boolean':'bool','dict':'dict','object':'dict','list':'list'}.get(str(b.get('type','')).lower(),'object')
  lines.append('# '+desc);lines.append(name+': '+typ+' = '+format_value(b.get('value')))
 lines.append('binding_ids: dict = '+format_value(ids));lines.append('binding_metadata: dict = '+format_value(metadata))
 rest={k:v for k,v in context.items() if k not in {'goal','purpose','constraints','active_task','beliefs','active_history','available_actions','bindings'}}
 if rest:lines.append('other_context: dict = '+format_value(rest))
 return '\n'.join(lines)
