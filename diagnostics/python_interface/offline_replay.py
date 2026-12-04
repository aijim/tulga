"""Re-evaluate saved code under the explicitly revised bounded generator interpreter."""
import json,ast
from decimal import Decimal
from pathlib import Path
from runtime.python_interface.core import Interpreter
from diagnostics.symbolic.computation_experiment import get_case as count_case
from diagnostics.symbolic.refund_experiment import get_case as refund_case

rows=[]
for kind in ('count','refund'):
 case=count_case() if kind=='count' else refund_case();values={'product':case['product']} if kind=='count' else case['values'];expected=Decimal(str(case['expected_count'] if kind=='count' else case['expected_difference']))
 for condition in ('P2','P3'):
  original=json.loads(Path(f'results/python_interface/computation_{kind}_{condition}.json').read_text());code=original.get('output','').strip();code=code.removeprefix('```python').removesuffix('```').strip();entry={'case_id':kind,'condition':condition,'source_record':f'computation_{kind}_{condition}.json','interpreter':'revised: bounded generator expressions','new_model_calls':0}
  try:
   machine=Interpreter(values);machine.evaluate(code);value=Decimal(str(machine.env['answer']));entry['value']=str(value);entry['exact_numeric_match']=value==expected;entry['currency_cent_match']=(value.quantize(Decimal('.01'))==expected.quantize(Decimal('.01'))) if kind=='refund' else None
  except Exception as exc:entry['error']=f'{type(exc).__name__}: {exc}'
  rows.append(entry)
Path('results/python_interface/offline_replay.json').write_text(json.dumps(rows,indent=2));print(json.dumps(rows,indent=2))
