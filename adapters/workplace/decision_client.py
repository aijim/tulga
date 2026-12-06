"""Narrow, audited normalization of an unambiguous known-capability decision."""
import json
from dataclasses import replace

class DecisionClient:
    def __init__(self,client,capability_names):
        self.client=client;self.capability_names=set(capability_names);self.normalizations=[]
    def complete(self,prompt):
        response=self.client.complete(prompt)
        try:decision=json.loads(response.text)
        except (TypeError,ValueError):return response
        if not isinstance(decision,dict):return response
        name=decision.get('kind')
        if name not in self.capability_names or set(decision)-{'kind','name','arguments'} or not isinstance(decision.get('arguments'),dict):return response
        if 'name' in decision and decision['name']!=name:return response
        normalized={'kind':'tool','name':name,'arguments':decision['arguments']}
        text=json.dumps(normalized,ensure_ascii=False)
        self.normalizations.append({'prompt':prompt,'original':response.text,'normalized':text,'reason':'known capability used as decision kind'})
        return replace(response,text=text)
