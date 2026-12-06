"""Summarize private benchmark metrics without exposing prompts or task data."""
import json
from pathlib import Path

ROOT=Path('results')

def usage_record(record):
    snapshot=record.get('response_snapshot') or {}; raw=snapshot.get('provider_response') or snapshot.get('raw_data') or {}; usage=raw.get('usage') or snapshot.get('usage') or {}
    inp=usage.get('input_tokens',usage.get('prompt_tokens'));out=usage.get('output_tokens',usage.get('completion_tokens'))
    if type(inp) is not int or type(out) is not int:return None
    details=usage.get('input_tokens_details') or usage.get('prompt_tokens_details') or {};model=record['model'];cache=details.get('cached_tokens');writes=details.get('cache_write_tokens');wd=details.get('cache_write_tokens_details') or {};w30=wd.get('ttl_30m_tokens',0);w12=wd.get('ttl_12h_tokens',0);cache_known=type(cache) is int;write_known=type(writes) is int
    cache=cache if cache_known else 0
    if not write_known and model!='gpt-6.2-sol':writes=0;write_known=True
    detail_complete=(writes==w30+w12);long=inp>272000
    if model=='gpt-6.2-sol': rates=(4 if long else 2,.2 if long else .1,5 if long else 2.5,10 if long else 5,15 if long else 10)
    elif model=='gpt-4.1-mini':rates=(.4,.1,.4,.4,1.6)
    elif model=='gpt-5.4-mini-2026-03-17':rates=(.75,.075,.75,.75,4.5)
    elif model=='gpt-5.5':rates=(10 if long else 5,1 if long else .5,10 if long else 5,10 if long else 5,45 if long else 30)
    else:return None
    ordinary=inp-cache-w30-w12
    estimate=(ordinary*rates[0]+cache*rates[1]+w30*rates[2]+w12*rates[3]+out*rates[4])/1_000_000 if ordinary>=0 and detail_complete else None
    return {'input':inp,'output':out,'cached':cache if cache_known else None,'cache_write':writes if write_known else None,'reasoning':(usage.get('output_tokens_details') or {}).get('reasoning_tokens'),'estimated_usd':estimate,'cache_accounting_complete':cache_known and (write_known if model=='gpt-6.2-sol' else True) and detail_complete}


def summarize(result_file, inference_file, benchmark, condition):
    result=json.loads(result_file.read_text());records=json.loads(inference_file.read_text());metrics={};unknown=False
    for record in records:
        purpose=record['purpose'];m=metrics.setdefault(purpose,{'calls':0,'input':0,'output':0,'cached':0,'cache_write':0,'estimated_usd':0.0,'unknown_usage':0,'unknown_cache_categories':0})
        m['calls']+=1;u=usage_record(record)
        if u is None:m['unknown_usage']+=1;unknown=True;continue
        for key in ('input','output','cached','cache_write'):
            if u[key] is not None:m[key]+=u[key]
        if u['estimated_usd'] is None:m['unknown_usage']+=1;unknown=True
        else:m['estimated_usd']+=u['estimated_usd']
        if not u['cache_accounting_complete']:m['unknown_cache_categories']+=1;unknown=True
    if benchmark=='tau2':
        reward=result.get('official_reward');term=result.get('termination') or result.get('status');reward_info=(result.get('simulation') or {}).get('reward_info') or {};needs=bool(reward_info.get('nl_assertions') or reward_info.get('communicate_checks'));unmetered=needs and not metrics.get('official_evaluator')
    else:
        reward=(result.get('official_evaluation') or {}).get('success');term=result.get('status');unmetered=False
    return {'task':result.get('task',result.get('task_id')),'condition':condition,'official_score':reward,'termination':term,'latency_seconds':result.get('elapsed_seconds'),'usage':metrics,'evaluator_usage_unobserved':unmetered,'unknown_or_incomplete_cost':unknown or unmetered,'source':str(result_file)}


def main():
    rows=[]
    for d in (ROOT/'performance_baseline_accuracy_20261206/retail',ROOT/'performance_baseline_metered_20261206/retail',ROOT/'performance_baseline_metered_v2_20261206/retail',ROOT/'performance_baseline_history_retry_20261206/retail'):
        if not d.exists():continue
        for f in sorted(set(d.glob('*_full_history.json')) | set(d.glob('*_history.json'))):
            x=f.with_name(f.stem+'_inferences.json')
            if x.exists():rows.append(summarize(f,x,'tau2','H' if f.stem.endswith('_history') and not f.stem.endswith('_full_history') else 'R'))
    d=ROOT/'performance_baseline_appworld_v2_20261206/runs'
    if d.exists():
        for f in sorted(d.glob('*_R.json'))+sorted(d.glob('*_H.json')):
            x=f.with_name(f.stem+'_inferences.json')
            if x.exists():rows.append(summarize(f,x,'appworld',f.stem[-1]))
    output=ROOT/'performance_baseline_summary_20261206.json';output.write_text(json.dumps(rows,indent=2)+'\n');output.chmod(0o600);print('summarized',len(rows),'runs; private metric report saved')
if __name__=='__main__':main()
