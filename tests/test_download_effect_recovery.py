import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tulga.adapters.workplace.docker_backend import DockerWorkspaceBackend, _SCRIPT
from tulga.runtime.unified.core import Action, ActionExecutionError, ActionRegistry, TaskRuntime
from tulga.runtime.unified.skills import SkillExecutor, SkillPlanner
from tests.test_hybrid_agent import FakeClient


class DownloadEffectTests(unittest.TestCase):
    def test_404_script_does_not_touch_existing_destination(self):
        class Session:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def get(self, *args, **kwargs): return SimpleNamespace(status_code=404)
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'existing'; path.write_text('original')
            script=_SCRIPT.replace("pathlib.Path('/workspace')",f'pathlib.Path({temp!r})')
            req={'op':'download_document','remote_path':'missing','path':str(path)}
            output=io.StringIO()
            with patch.dict(sys.modules, {'requests':SimpleNamespace(Session=Session)}), patch.dict('os.environ',{'TULGA_OWNCLOUD_USERNAME':'u','TULGA_OWNCLOUD_PASSWORD':'p'}), patch('sys.stdin',io.StringIO(json.dumps(req))), patch('sys.stdout',output):
                with self.assertRaises(SystemExit) as e:exec(script,{'__name__':'__main__'})
            self.assertEqual(e.exception.code,0)
            self.assertEqual(path.read_text(),'original')
            self.assertEqual(json.loads(output.getvalue())['_failure']['effect_status'],'failed_before_effect')

    def test_only_explicit_404_marker_is_pre_effect(self):
        backend=DockerWorkspaceBackend('fake',owncloud_credentials=('u','p'))
        marker={'_failure':{'effect_status':'failed_before_effect','error_code':'source_not_found'}}
        with patch('tulga.adapters.workplace.docker_backend.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout=json.dumps(marker),stderr='')):
            with self.assertRaises(ActionExecutionError) as cm:backend.execute('download_document',{'remote_path':'missing','path':'/workspace/file'},'x')
        self.assertEqual(cm.exception.error_code,'source_not_found')
        with patch('tulga.adapters.workplace.docker_backend.subprocess.run',return_value=SimpleNamespace(returncode=1,stdout='',stderr='write failed')):
            with self.assertRaises(RuntimeError) as cm:backend.execute('download_document',{'remote_path':'exists','path':'/workspace/file'},'x')
        self.assertNotIsInstance(cm.exception,ActionExecutionError)

    def test_corrected_download_replans_and_survives_snapshot(self):
        calls=[];registry=ActionRegistry()
        def download(path):
            calls.append(path)
            if path=='missing':raise ActionExecutionError('HTTP 404',effect_status='failed_before_effect',error_code='source_not_found')
            return {'path':path}
        registry.register(Action('download',download,{'path':'str'},'dict',execution_type='external_mutation'))
        runtime=TaskRuntime(registry)
        def step(i,path):return {'id':i,'skill':'native_action','goal':'download','inputs':{'name':'download','arguments':{'path':path}},'output':i}
        failed=step('failed','missing');failed['depends_on']=['sum']
        plan={'steps':[{'id':'sum','skill':'calculate','goal':'sum','inputs':{'values':[1,2]},'output':'total'},failed]}
        preserved=[]
        def replan(root,error):
            preserved.append(runtime.retrieve_binding(root,root+':total').value)
            return {'steps':[step('corrected','exists')]}
        runner=SkillExecutor(runtime,SkillPlanner(FakeClient([])),native_fn=lambda f,n,a,k:runtime.execute_action(f,n,a,idempotency_key=k),replan_fn=replan)
        runner.install('test',plan,'root');runner.state.setdefault('selection',{})['root']='model_generated';runner.state.setdefault('budgets',{})['root']={'remaining':2,'calls':0}
        runner.run_until_idle(); self.assertEqual(calls,['missing','exists']);self.assertEqual(runtime.frames['root'].status,'completed')
        self.assertEqual(preserved,[3]);self.assertEqual(runtime.store.archived('root:total').value,3)
        outcome=runner.state['outcomes']['root'][0];self.assertEqual(outcome['effect_status'],'failed_before_effect');self.assertFalse(outcome['uncertain_side_effect'])
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'snapshot';runtime.save(path);restored=TaskRuntime.load(path,registry=registry)
            self.assertEqual(restored.agent_state['__skills__']['outcomes']['root'][0]['error_code'],'source_not_found')

    def test_unknown_write_failure_stays_blocked_and_bounded(self):
        calls=[];registry=ActionRegistry()
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);destination=Path(temp.name)/'partial'
        def write(path):calls.append(path);destination.write_text('partial');raise RuntimeError('write interrupted')
        registry.register(Action('download',write,{'path':'str'},'dict',execution_type='external_mutation'))
        runtime=TaskRuntime(registry)
        def step(i,path):return {'id':i,'skill':'native_action','goal':'download','inputs':{'name':'download','arguments':{'path':path}},'output':i}
        runner=SkillExecutor(runtime,SkillPlanner(FakeClient([])),native_fn=lambda f,n,a,k:runtime.execute_action(f,n,a,idempotency_key=k),replan_fn=lambda root,error:{'steps':[step('again','different')]})
        runner.install('test',{'steps':[step('first','source')]},'root');runner.state.setdefault('selection',{})['root']='model_generated';runner.state.setdefault('budgets',{})['root']={'remaining':2,'calls':0}
        runner.run_until_idle();self.assertEqual(calls,['source']);self.assertEqual(runtime.frames['root'].status,'blocked')
        self.assertEqual(destination.read_text(),'partial')
        self.assertEqual(runner.state['outcomes']['root'][0]['effect_status'],'unknown_effect')

    def test_authentication_text_does_not_prove_no_mutation(self):
        calls=[];registry=ActionRegistry()
        def write(path):calls.append(path);raise RuntimeError('HTTP 401 after uncertain write')
        registry.register(Action('write',write,{'path':'str'},'dict',execution_type='external_mutation'))
        runtime=TaskRuntime(registry)
        def step(i):return {'id':i,'skill':'native_action','goal':'write','inputs':{'name':'write','arguments':{'path':i}},'output':i}
        runner=SkillExecutor(runtime,SkillPlanner(FakeClient([])),native_fn=lambda f,n,a,k:runtime.execute_action(f,n,a,idempotency_key=k),replan_fn=lambda root,error:{'steps':[step('again')]})
        runner.install('test',{'steps':[step('first')]},'root');runner.state.setdefault('selection',{})['root']='model_generated';runner.state.setdefault('budgets',{})['root']={'remaining':2,'calls':0}
        runner.run_until_idle();self.assertEqual(calls,['first']);self.assertEqual(runtime.frames['root'].status,'blocked')
        outcome=runner.state['outcomes']['root'][0];self.assertEqual(outcome['error_type'],'authentication_error');self.assertEqual(outcome['effect_status'],'unknown_effect')

if __name__=='__main__':unittest.main()
