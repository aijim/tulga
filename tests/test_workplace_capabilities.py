import os
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from tulga.adapters.workplace.docker_backend import DockerWorkspaceBackend

class WorkplaceCapabilityTests(unittest.TestCase):
 def test_file_credentials_are_outside_action_arguments_and_snapshot(self):
  b=DockerWorkspaceBackend('test-container',owncloud_credentials=('test-user','test-secret'))
  self.assertEqual(b.capability_readiness()['owncloud']['status'],'configured')
  with patch('tulga.adapters.workplace.docker_backend.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout='{"entries":[],"complete":true}',stderr='')) as run:
   result=b.execute('list_documents',{'remote_path':''},'id')
  self.assertEqual(result['value']['entries'],[])
  self.assertNotIn('test-secret',repr(run.call_args.args));self.assertNotIn('test-secret',run.call_args.kwargs['input'])
  self.assertEqual(run.call_args.kwargs['env']['TULGA_OWNCLOUD_PASSWORD'],'test-secret')
 def test_missing_credentials_and_traversal_rejected(self):
  with patch.dict(os.environ,{},clear=True):
   b=DockerWorkspaceBackend('test-container')
   self.assertEqual(b.capability_readiness()['owncloud']['status'],'authorization_required')
   with self.assertRaises(PermissionError):b.execute('list_documents',{'remote_path':''},'id')
  for path in ('../secrets','/root','a/../b','a\\b','%2e%2e/private','a%2fb'):
   with self.assertRaises(ValueError):b.validate('download_document',{'remote_path':path,'path':'/workspace/a'})
 def test_owncloud_denial_is_normalized(self):
  b=DockerWorkspaceBackend('test-container',owncloud_credentials=('u','p'))
  with patch('tulga.adapters.workplace.docker_backend.subprocess.run',return_value=SimpleNamespace(returncode=1,stdout='',stderr='owncloud authorization_required_or_denied')):
   with self.assertRaisesRegex(PermissionError,'authorization_required_or_denied'):b.execute('list_documents',{'remote_path':''},'id')
