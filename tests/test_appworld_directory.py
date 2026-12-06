import json, unittest
from tulga.adapters.appworld.directory import CapabilityDirectory
from tests.test_appworld_adapter import World

class DirectoryTests(unittest.TestCase):
 def test_discovery_validation_and_execution_share_authorization(self):
  world=World(); d=CapabilityDirectory(world)
  self.assertEqual(d.execute('discover_applications',{},'a')['value']['applications'],['notes'])
  result=d.execute('discover_actions',{'application':'notes','offset':'0'},'b')['value']
  self.assertEqual(result['actions'][0]['name'],'notes__add');self.assertTrue(result['complete'])
  self.assertIn('schema',d.execute('describe_action',{'action':'notes__add'},'c')['value'])
  with self.assertRaises(ValueError):d.execute('describe_action',{'action':'private__read'},'x')
  with self.assertRaises(Exception):d.execute('invoke_action',{'action':'notes__add','arguments_json':'{}'},'x')
  d.execute('invoke_action',{'action':'notes__add','arguments_json':json.dumps({'text':'hi'})},'d')
  self.assertEqual(len(world.calls),1)
 def test_pagination_and_invalid_offset(self):
  d=CapabilityDirectory(World())
  for i in range(30):d.source.docs['notes__a'+str(i)]={'schema':{'type':'object'},'description':'x'}
  result=d.execute('discover_actions',{'application':'notes','offset':'0'},'a')['value']
  self.assertEqual(result['total'],31);self.assertEqual(len(result['actions']),25);self.assertFalse(result['complete'])
  with self.assertRaises(ValueError):d.validate('discover_actions',{'application':'notes','offset':'-1'})
