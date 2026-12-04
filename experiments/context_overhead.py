"""Component token estimates for saved frozen prompts; no API calls."""
import csv,json,statistics
from collections import defaultdict
from pathlib import Path
import tiktoken
ENC=tiktoken.get_encoding('o200k_base');OUT=Path('results/context_overhead');OUT.mkdir(parents=True,exist_ok=True)
def tok(value):return len(ENC.encode(json.dumps(value,ensure_ascii=False,default=str)))
def parts_a1(p):
 c=p['runtime_context'];h=p['visible_history'];bindings=c.get('bindings',[])
 groups={'system_instructions':p.get('instruction',''),'domain_policy':p.get('policy',''),'native_action_schemas':p.get('native_actions',[]),'task_goals_and_constraints':{'goal':c.get('goal'),'constraints':c.get('constraints',[])},'task_frames':c.get('active_task',{}),'binding_values':[b.get('value') for b in bindings],'binding_metadata':[{k:v for k,v in b.items() if k!='value'} for b in bindings],'raw_observations':[m for m in h if isinstance(m,dict) and m.get('role')=='tool'],'interaction_history':[m for m in h if not (isinstance(m,dict) and m.get('role')=='tool')],'runtime_events':c.get('active_history',[]),'duplicate_action_descriptions':c.get('available_actions',[]),'beliefs':c.get('beliefs',{}),'other':{'purpose':c.get('purpose'),'skills':p.get('generic_skills_available',[])}}
 return {k:tok(v) for k,v in groups.items()},len(bindings)
def parts_a0(c):
 h=[{k:v for k,v in m.items() if k in ('role','content','tool_calls','id','requestor')} for m in c.get('prompt',[])];system=[m for m in h if m.get('role')=='system'];tools=[m for m in h if m.get('role')=='tool'];other=[m for m in h if m.get('role') not in ('system','tool')]
 return {'system_and_policy':tok(system),'native_action_schemas':tok(c.get('tool_schemas',[])),'raw_observations':tok(tools),'interaction_history':tok(other)},0

def main():
 data=[]
 for arch in ('A0','A1'):
  for model in ('mini','sol','astra'):
   for task in range(5):
    path=Path(f'results/frozen_matrix_matched/{arch}_{model}_{task}.json')
    if not path.exists():continue
    record=json.loads(path.read_text())
    for index,c in enumerate(record.get('calls',[]),1):
     if not isinstance(c.get('prompt'),(dict if arch=='A1' else list)):continue
     parts,count=parts_a1(c['prompt']) if arch=='A1' else parts_a0(c);row={'architecture':arch,'model':model,'task':task,'step':index,'provider_input_tokens':(c.get('usage') or {}).get('prompt_tokens'),'binding_count':count,**parts};data.append(row)
 keys=sorted(set().union(*(r.keys() for r in data)));
 with (OUT/'prompt_components.csv').open('w',newline='') as f:
  writer=csv.DictWriter(f,fieldnames=keys);writer.writeheader();writer.writerows(data)
 summary={}
 for arch in ('A0','A1'):
  for model in ('mini','sol','astra'):
   rows=[r for r in data if r['architecture']==arch and r['model']==model];nums=[r['provider_input_tokens'] for r in rows if r['provider_input_tokens'] is not None]
   summary[arch+'_'+model]={'invocations':len(rows),'provider_mean_input':statistics.mean(nums) if nums else None,'mean_bindings':statistics.mean(r['binding_count'] for r in rows),'components':{k:statistics.mean(r.get(k,0) for r in rows) for k in keys if k not in {'architecture','model','task','step','provider_input_tokens','binding_count'}}}
 (OUT/'summary.json').write_text(json.dumps(summary,indent=2));
 import matplotlib;matplotlib.use('Agg');import matplotlib.pyplot as plt
 fig,axes=plt.subplots(1,2,figsize=(15,5));colors=plt.get_cmap('tab20');models=('mini','sol','astra');categories=['domain_policy','task_goals_and_constraints','native_action_schemas','duplicate_action_descriptions','binding_values','binding_metadata','raw_observations','interaction_history','runtime_events','system_instructions','task_frames','beliefs','other'];bottom=[0,0,0]
 for i,k in enumerate(categories):
  vals=[summary['A1_'+m]['components'][k] for m in models];axes[0].bar(models,vals,bottom=bottom,label=k,color=colors(i));bottom=[a+b for a,b in zip(bottom,vals)]
 axes[0].set_title('A1 mean estimated tokens per call');axes[0].legend(fontsize=7,loc='upper left',bbox_to_anchor=(1.02,1));axes[0].set_ylabel('estimated tokens')
 for arch in ('A0','A1'):
  subset=[r for r in data if r['architecture']==arch and r['model']=='sol'];steps=sorted(set(r['step'] for r in subset));vals=[statistics.mean(r['provider_input_tokens'] for r in subset if r['step']==s and r['provider_input_tokens'] is not None) for s in steps];axes[1].plot(steps,vals,label=arch,marker='.')
 axes[1].set_title('Sol prompt growth (available calls)');axes[1].set_xlabel('Decision number');axes[1].set_ylabel('provider input tokens');axes[1].legend();fig.tight_layout();fig.savefig(OUT/'component_and_growth.png',dpi=160,bbox_inches='tight')
 fig2,ax=plt.subplots(figsize=(8,4))
 for model in models:
  subset=[r for r in data if r['architecture']=='A1' and r['model']==model];steps=sorted(set(r['step'] for r in subset));ax.plot(steps,[statistics.mean(r['binding_count'] for r in subset if r['step']==s) for s in steps],marker='.',label=model)
 ax.set(xlabel='Decision number',ylabel='Mean visible bindings',title='Binding counts by decision (available calls)');ax.legend();fig2.tight_layout();fig2.savefig(OUT/'binding_growth.png',dpi=160)
 taskdir=OUT/'tasks';taskdir.mkdir(exist_ok=True)
 for model in models:
  for task in range(5):
   sub=[r for r in data if r['architecture']=='A1' and r['model']==model and r['task']==task]
   if not sub:continue
   fig3,ax=plt.subplots(figsize=(11,5));xs=[r['step'] for r in sub];base=[0]*len(sub)
   for i,k in enumerate(categories):
    vals=[r.get(k,0) for r in sub];ax.bar(xs,vals,bottom=base,color=colors(i),label=k);base=[a+b for a,b in zip(base,vals)]
   ax.plot(xs,[r.get('provider_input_tokens') or 0 for r in sub],color='black',marker='.',label='provider input')
   ax.set(title=f'A1 {model} task {task}: independent component estimates',xlabel='Decision',ylabel='Tokens (approximate)');ax.legend(fontsize=6,bbox_to_anchor=(1.02,1),loc='upper left');fig3.tight_layout();fig3.savefig(taskdir/f'{model}_{task}.png',dpi=130,bbox_inches='tight');plt.close(fig3)


if __name__=='__main__':main()
