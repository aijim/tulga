"""Aggregate A4 program outcomes and benchmark metrics."""
import ast,json,statistics
from collections import Counter
from pathlib import Path

def summarize(root):
 runs=[json.loads(p.read_text()) for p in sorted(root.glob('[0-4].json'))];records=[r for r in runs if r.get('metrics')];programs=[p for r in runs for p in r.get('programs',[])];valid=[p for p in programs if p['status']=='executed'];operations=0;field_accesses=0
 for p in valid:
  try:
   field_accesses+=sum(isinstance(n,(ast.Attribute,ast.Subscript)) for n in ast.walk(ast.parse(p['code'])))
   operations+=sum(isinstance(n,(ast.BinOp,ast.Compare,ast.ListComp,ast.GeneratorExp,ast.If,ast.IfExp)) or isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in ('sum','len','min','max','cents') for n in ast.walk(ast.parse(p['code'])))
  except (SyntaxError,TypeError):pass
 def mean(key):
  vals=[r['metrics'][key] for r in records if r['metrics'].get(key) is not None];return statistics.mean(vals) if vals else None
 return {'records':len(runs),'scored':len(records),'success':sum(r['metrics']['official_reward']==1 for r in records),'calls':sum(len(r['calls']) for r in runs),'programs':len(programs),'executed_programs':len(valid),'rejected_programs':len(programs)-len(valid),'rejection_reasons':dict(Counter(p.get('error') for p in programs if p['status']=='rejected')),'programs_using_binding_variables':sum(bool(p.get('binding_variables_used')) for p in valid),'programs_with_local_assignments':sum(bool(p.get('local_assignments')) for p in valid),'static_field_access_nodes':field_accesses,'static_local_operation_nodes':operations,'native_tool_interactions':sum(p.get('interaction') not in (None,'respond') for p in valid),'mean_input_tokens_per_task':mean('input_tokens'),'mean_output_tokens_per_task':mean('output_tokens'),'mean_latency_seconds':mean('latency_seconds'),'reasoning_tokens':sum(c.get('reasoning_tokens') or 0 for r in runs for c in r.get('calls',[])),'tool_errors':sum(r['metrics'].get('invalid_tool_results',0) for r in records),'identifier_errors':'not independently annotated','computation_correctness':'no benchmark computation oracle applied'}
def main():
 for root in (Path('results/python_a4'),Path('results/python_a4_retest')):
  result=summarize(root);(root/'summary.json').write_text(json.dumps(result,indent=2));print(root,json.dumps(result,indent=2))
if __name__=='__main__':main()
