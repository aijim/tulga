import unittest
from experiments.rocketchat_reference_transfer import SelfChat,MaskedClient
class SelfChatTests(unittest.TestCase):
 def test_post_is_confined_to_self_room_and_verified(self):
  b=object.__new__(SelfChat);b.username='demo-user';b.room='self-room';b.events=[];sent=[]
  def post(path,payload):sent.append((path,payload));return {'message':{'_id':'message-1'}}
  def get(path,params=None):return {'message':{'msg':'demo-user','rid':'self-room'}} if path=='chat.getMessage' else {'username':'demo-user'}
  b._post=post;b._get=get;out=b.execute('post_to_self',{'text':'demo-user'},'e')
  self.assertEqual(sent,[('chat.postMessage',{'roomId':'self-room','text':'demo-user'})]);self.assertTrue(out['value']['independently_verified']);self.assertNotIn('demo-user',str(b.events))
 def test_invalid_and_empty_destination_values_rejected(self):
  b=object.__new__(SelfChat)
  with self.assertRaises(ValueError):b.validate('post_to_self',{'text':''})
  with self.assertRaises(ValueError):b.validate('post_to_self',{'text':'x','recipient':'someone'})
