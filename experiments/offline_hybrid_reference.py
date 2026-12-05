"""Offline oracle reference and context-size measurements; never contacts a service."""
import hashlib,json,socket,tempfile
socket.socket.connect=lambda *a,**k:(_ for _ in ()).throw(RuntimeError('offline'))
socket.socket.connect_ex=socket.socket.connect
import tiktoken
from runtime.unified.core import TaskRuntime,Action,ScopedStore
from runtime.unified.information import InformationResolver
from runtime.execution_binding.references import resolve_reference
from runtime.artifacts.views import binding_view

def enc(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def main():
 table=lambda n:{'schema':{'id':'string','value':'integer'},'rows':[{'id':f'item-{i:05d}','value':i} for i in range(n)]}
 examples={'scalar':73,'short_identifier':'item-001234','structured_record':{'id':'item-001234','price':'19.95','flags':['ready','paid']},'table':table(10),'large_table':table(5000),'document':'Annual report paragraph. '*8000,'document_collection':['Document '+str(i)+' metrics and notes. '*1200 for i in range(8)]}
 counts=[];calls=[];tokenizer=tiktoken.get_encoding('o200k_base')
 with tempfile.TemporaryDirectory() as tmp:
  r=TaskRuntime();r.enable_artifacts(tmp,threshold=1024);r.create_task('source',task_id='one');r.create_task('other',task_id='other')
  def sink(payload):calls.append(hashlib.sha256(enc(payload)).hexdigest());return {'bytes':len(enc(payload))}
  r.registry.register(Action('sink',sink,{'payload':'json'},'dict',execution_type='pure_computation'))
  resolver=InformationResolver(r);auth=resolver.workspace_authorization()
  for n,(kind,value) in enumerate(examples.items()):
   bid='one:item_'+str(n);r.create_binding('one',{'id':bid,'name':kind,'data_type':'json'});r.resolve_binding('one',bid,value,{'source':'offline_fixture','kind':kind})
   b=r.retrieve_binding('one',bid);reference={'$ref':{'binding':bid,'path':[]}}
   assert resolve_reference(ScopedStore(r,'one'),reference['$ref'])==value
   try:resolve_reference(ScopedStore(r,'other'),reference['$ref'])
   except PermissionError:pass
   else:raise AssertionError('cross-task binding scope failure')
   try:resolver.get_data(b.data_ref,{**auth,'principal':'other'})
   except PermissionError:pass
   else:raise AssertionError('cross-principal authorization failure')
   assert resolver.get_data(b.data_ref,auth)==value
   r.execute_action('one','sink',{'payload':reference});assert calls[-1]==hashlib.sha256(enc(value)).hexdigest()
   original={'id':bid,'name':kind,'type':'json','value':value,'version':b.version,'provenance':b.provenance}
   view=binding_view(original,'auto',max_inline_bytes=32768)
   full=enc(original);projected=enc(view);literal=enc({'payload':value});refbytes=enc({'payload':reference})
   counts.append({'case':kind,'literal_argument_bytes':len(literal),'reference_argument_bytes':len(refbytes),'object_id_bytes':len(b.data_ref.encode()),'full_context_bytes':len(full),'presented_context_bytes':len(projected),'full_estimated_tokens':len(tokenizer.encode(full.decode())),'presented_estimated_tokens':len(tokenizer.encode(projected.decode())),'directly_complete':view.get('complete',False),'reference_hydrated_exact':True,'authorized_get_exact':True,'cross_scope_denied':True,'other_principal_denied':True,'provenance_present':bool(b.provenance)})
 print(json.dumps({'kind':'synthetic deterministic oracle; not model reference selection or provider usage','cases':counts},indent=2))
if __name__=='__main__':main()
