"""Replay recorded failed table specs offline; output contains no table rows."""
import json
import socket
from copy import deepcopy
from pathlib import Path

socket.socket.connect=lambda *args,**kwargs: (_ for _ in ()).throw(OSError('offline'))
from runtime.data_processing.table import transform

ROOT=Path('results/post_stage6_diagnostic_20_20261206/runs/hr-check-attendance-multiple-days-department-with-chat/R')

def minutes(value):
    hour,minute=map(int,value.split(':'))
    return 60*hour+minute

def main():
    records=json.loads((ROOT/'inferences.json').read_text())
    context=json.loads(records[9]['request_snapshot']['prompt'])
    table=next(b['value'] for b in context['bindings'] if b['id']=='workplace:action_9')
    expected=['unsupported derived operation','unsupported derived operation','invalid time difference']
    for i,error in zip((9,10,11),expected):
        decision=json.loads(records[i]['response_snapshot']['text'])
        assert decision['name']=='process_table'
        spec=json.loads(decision['arguments']['spec_json'])
        try:transform(table,spec)
        except ValueError as exc:assert str(exc).startswith(error)
        else:raise AssertionError('historical invalid specification unexpectedly succeeded')
        corrected=deepcopy(spec)
        for rule in corrected['derived']:
            function=rule.get('function') or rule.get('rule') or rule.get('op') or rule.get('operation')
            for name in ('rule','op','operation','kind','type'):rule.pop(name,None)
            rule['function']=function
        output,_=transform(table,corrected)
        fields=[x['as'] for x in corrected['derived']]
        assert len(output['rows'])==len(table['rows'])==170
        for source,result in zip(table['rows'],output['rows']):
            assert result[fields[0]]==minutes(source['Clock-out'])-minutes(source['Clock-in'])
            assert result[fields[1]]==int(1050<=minutes(source['Clock-out'])<=1080)
            assert result[fields[2]]==int(minutes(source['Clock-in'])>540)
        fixture={'schema':table['schema'],'rows':[{'Name':'X','Date':'2026-01-01','Clock-in':'09:00','Clock-out':v} for v in ('17:29','17:30','18:00','18:01')]}
        edges,_=transform(fixture,corrected)
        assert [r[fields[1]] for r in edges['rows']]==[0,1,1,0]
        print('model call',i,'reproduced:',error,'; corrected 170 rows and boundary values verified')
if __name__=='__main__':main()
