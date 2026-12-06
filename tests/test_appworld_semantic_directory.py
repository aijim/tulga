import unittest,json
from types import SimpleNamespace
from tulga.adapters.appworld.semantic_directory import SemanticDirectory
from tests.test_appworld_adapter import World
class Embeddings:
 def create(self,model,input,encoding_format):
  return SimpleNamespace(data=[SimpleNamespace(index=i,embedding=[1.,float(i)]) for i,_ in enumerate(input)],usage=None)
class SemanticDirectoryTests(unittest.TestCase):
 def test_search_batch_cache_and_authorization(self):
  d=SemanticDirectory(World(),SimpleNamespace(embeddings=Embeddings()))
  x=d.execute('search_actions',{'query':'add a note'},'1')['value'];self.assertEqual(x['candidates'][0]['name'],'notes__add');self.assertFalse(x['complete'])
  d.execute('describe_actions',{'actions_json':json.dumps(['notes__add'])},'2');self.assertIn('notes__add',d.discovered)
  with self.assertRaises(ValueError):d.execute('describe_actions',{'actions_json':json.dumps(['private__read'])},'3')
  self.assertEqual([x['purpose'] for x in d.embedding_calls],['index','query'])
