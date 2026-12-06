import unittest,json
from types import SimpleNamespace
from tulga.adapters.appworld.persistent_directory import PersistentSemanticDirectory
from tests.test_appworld_adapter import World
from tests.test_appworld_semantic_directory import Embeddings
class DirectorySnapshotTests(unittest.TestCase):
 def test_restore_rechecks_current_authorization(self):
  client=SimpleNamespace(embeddings=Embeddings());a=PersistentSemanticDirectory(World(),client)
  a.execute('describe_actions',{'actions_json':json.dumps(['notes__add'])},'1')
  b=PersistentSemanticDirectory(World(),client);b.restore_state(a.snapshot_state());self.assertIn('notes__add',b.discovered)
  with self.assertRaises(ValueError):b.restore_state({'version':1,'discovered_actions':['private__read']})
