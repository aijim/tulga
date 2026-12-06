"""Generic correlated RocketChat reply subscription using native service APIs."""
import json
from datetime import datetime
from urllib.parse import urlencode

def timestamp(value):
    return datetime.fromisoformat(value.replace('Z','+00:00')).timestamp()

class RocketChatReplies:
    def __init__(self, service):self.service=service
    @property
    def tulga_controller_factory(self):
        from tulga.adapters.workplace.event_agent import WorkplaceEventAgent
        return WorkplaceEventAgent
    def list_capabilities(self):
        return [{'name':'wait_for_message','description':'Suspend until a message from the given sender (RocketChat user ID or username) arrives in a direct-message room after an ISO timestamp. Pass the RocketChat authentication headers as a JSON object string.','asynchronous':True,'inputs':{'room_id':'str','sender':'str','after_timestamp':'str','headers':'str'}},{'name':'request_reply','description':'Send a direct message and suspend until a reply arrives from its recipient; sender is the recipient’s RocketChat user ID or username. Pass the RocketChat authentication headers as a JSON object string.','asynchronous':True,'inputs':{'room_id':'str','sender':'str','text':'str','headers':'str'}}]
    def validate(self,name,args):
        expected={'room_id','sender','after_timestamp','headers'} if name=='wait_for_message' else {'room_id','sender','text','headers'} if name=='request_reply' else set()
        if not expected or not isinstance(args,dict) or set(args)!=expected or any(not isinstance(v,str) or not v for v in args.values()):raise ValueError('invalid reply subscription')
        if name=='wait_for_message':timestamp(args['after_timestamp'])
        if not isinstance(json.loads(args['headers']),dict):raise ValueError('invalid authentication headers')
        return dict(args)
    def execute(self,name,args,execution_id):
        self.validate(name,args)
        if name=='wait_for_message':return {'status':'waiting'}
        headers=json.loads(args['headers']);headers['Content-Type']='application/json'
        result=self.service.execute('service_request',{'url':'http://the-agent-company.com:3000/api/v1/chat.postMessage','method':'POST','headers':json.dumps(headers),'body':json.dumps({'roomId':args['room_id'],'text':args['text']})},execution_id)
        response=result['value'];payload=json.loads(response['body'])
        if response['status_code']!=200 or not payload.get('success'):return {'status':'failed','error':'RocketChat rejected the message'}
        message=payload['message'];return {'status':'waiting','continuation':{'after_timestamp':message['ts'],'outgoing_id':message['_id']}}
    def poll_pending(self,execution_id,pending):
        args=self.validate(pending['action'],pending['arguments'])
        after=args['after_timestamp'] if pending['action']=='wait_for_message' else pending.get('continuation',{}).get('after_timestamp')
        if not after:raise ValueError('missing outgoing message timestamp')
        url='http://the-agent-company.com:3000/api/v1/im.history?'+urlencode({'roomId':args['room_id'],'count':'100'})
        result=self.service.execute('service_request',{'url':url,'method':'GET','headers':args['headers'],'body':''},execution_id)
        response=result['value']
        if response['status_code']!=200:return {'status':'failed','error':'RocketChat reply polling returned HTTP '+str(response['status_code'])}
        payload=json.loads(response['body'])
        if not payload.get('success'):return {'status':'failed','error':'RocketChat rejected reply polling'}
        messages=[]
        for m in payload.get('messages',[]):
            user=m.get('u') or {}
            if args['sender'] in (user.get('_id'), user.get('username')) and m.get('ts') and timestamp(m['ts'])>timestamp(after):messages.append(m)
        if not messages:return {'status':'waiting'}
        messages.sort(key=lambda m:timestamp(m['ts']))
        return {'status':'completed','value':messages[0]}
