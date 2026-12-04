"""Offline exact-field checks on a saved official workplace service observation."""
import hashlib,json
from types import SimpleNamespace
from pathlib import Path
from runtime.unified import TaskRuntime
from adapters.workplace.inspection import BindingInspectionBackend

def inspect():
 path=Path('results/workplace_w2/admin-make-spreadsheet/trace.json')
 trace=json.loads(path.read_text());observation=trace['runtime_snapshot']['observations']['result:ext_1f1c1486f9a54feb89d74d116312f260']
 raw=observation['content'];value=json.loads(raw)
 r=TaskRuntime();r.create_task('inspect saved service response',task_id='root');r.create_binding('root',{'id':'response','name':'service response','data_type':'dict'});r.resolve_binding('root','response',value,{'source':'saved official workplace observation'})
 b=BindingInspectionBackend();b.agent=SimpleNamespace(state=SimpleNamespace(runtime=r,active_frame='root'))
 def op(operation,options):return b.execute('inspect_binding',{'binding':'response','operation':operation,'options':json.dumps(options)},'offline')['value']
 try:op('full',{});full_rejected=False
 except ValueError:full_rejected=True
 status=op('field',{'path':['status_code']})
 body=value['body'];parts=[]
 for offset in range(0,len(body),4000):parts.append(op('field',{'path':['body'],'offset':offset,'limit':4000})['value'])
 return {'source':str(path),'source_action':'service_request','observation_bytes':len(raw.encode()),'body_characters':len(body),'status_field_exact':status['value']==value['status_code'],'full_rejected':full_rejected,'chunks':len(parts),'reconstructed_body_exact':''.join(parts)==body,'reconstructed_body_sha256':hashlib.sha256(''.join(parts).encode()).hexdigest(),'model_calls':0,'note':'preserves saved observed value only; does not independently verify source completeness or model selection'}
if __name__=='__main__':
 result=inspect();assert result['status_field_exact'] and result['full_rejected'] and result['reconstructed_body_exact'];print(json.dumps(result,indent=2))
