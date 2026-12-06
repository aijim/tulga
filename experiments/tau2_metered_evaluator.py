"""Experiment-only instrumentation for pinned tau2 model evaluators.

No evaluator prompt, judge model, scoring rule or agent context is changed.
A predeclared output cap and standard-tier request are enforced. Records may
contain evaluator-only information and must remain private to the experiment.
"""
from contextlib import contextmanager
import json
import os
from unittest.mock import patch
from experiments.history_provider_evidence import capture_provider_evidence, verify_provider_evidence
from runtime.unified.redaction import redact

ALLOWED = {'gpt-5.4-mini-2026-03-17', 'gpt-5.5'}


@contextmanager
def meter_evaluators(recorder, budget_error, output_cap=2048, ledger_error=None):
    import tau2.evaluator.evaluator_nl_assertions as nl
    import tau2.evaluator.evaluator_communicate as communicate
    originals = (nl.generate, communicate.generate)
    ledger_error = ledger_error or budget_error

    def wrap(original):
        def tracked(*args, **kwargs):
            model=kwargs.get('model')
            if model not in ALLOWED or args:
                raise budget_error('unexpected evaluator model or invocation shape')
            kwargs['max_tokens']=output_cap
            kwargs['num_retries']=0
            kwargs['service_tier']='default'
            messages=[m.model_dump(mode='json', exclude_none=True) for m in kwargs.get('messages',[])]
            request={'model':model,'messages':messages,'max_tokens':output_cap,'service_tier':'default',
                     'model_arguments':{k:v for k,v in kwargs.items() if k not in ('messages','model')}}
            if len(json.dumps(request,ensure_ascii=False,default=str).encode('utf-8')) > int(os.getenv('TULGA_MAX_PROMPT_BYTES','1000000')):
                raise budget_error('evaluator prompt limit exceeded')
            try:record,started=recorder.start(model,'official_evaluator',request,output_cap,kwargs.get('reasoning_effort'))
            except ledger_error as exc:raise budget_error('evaluator reservation rejected') from exc
            try:
                with capture_provider_evidence() as captured:
                    response=original(**kwargs)
            except Exception as exc:
                recorder.finish(record,started,error=exc)
                raise budget_error('evaluator provider failed') from exc
            snapshot=response.model_dump(mode='json',exclude_none=True)
            record.update(status='completed',response_snapshot=redact(snapshot))
            recorder.flush()
            try:
                snapshot['provider_response']=verify_provider_evidence(captured,snapshot,expected_model=model)
                if any(c.get('finish_reason')=='length' for c in (snapshot.get('raw_data') or {}).get('choices',[])):
                    raise ValueError('truncated evaluator output')
            except Exception as exc:
                record['evidence_error']=type(exc).__name__
                recorder.flush()
                raise budget_error('evaluator evidence invalid or output truncated') from exc
            try:recorder.finish(record,started,snapshot)
            except ledger_error as exc:raise budget_error('evaluator settlement rejected') from exc
            return response
        return tracked

    with patch.object(nl,'generate',wrap(originals[0])),patch.object(communicate,'generate',wrap(originals[1])):
        yield
