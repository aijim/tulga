"""Meter official workplace NPC/evaluator inference without changing their code.

Binds only to loopback, accepts only authenticated gpt-4.1-mini non-streaming
chat requests, and preserves requests apart from a predeclared output cap.
Private records and estimated reservations are separate from agent records.
"""
import argparse
import json
import os
import secrets
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from experiments.controlled_recording import BudgetExceeded, BudgetLedger, InferenceRecorder


def prepare(body, cap):
    request = json.loads(body)
    if not isinstance(request, dict) or request.get('model') not in ('gpt-4.1-mini', 'openai/gpt-4.1-mini'):
        raise ValueError('unapproved model')
    if request.get('stream'):
        raise ValueError('streaming unavailable to recorder')
    limits = [request[k] for k in ('max_tokens', 'max_completion_tokens') if k in request]
    if any(type(x) is not int or not 0 < x <= cap for x in limits):
        raise ValueError('output cap exceeded')
    if not limits:
        request['max_tokens'] = cap
    return request


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--port', type=int, required=True)
    p.add_argument('--output-dir', required=True)
    p.add_argument('--ledger-path')
    p.add_argument('--budget', type=float, default=2)
    p.add_argument('--output-cap', type=int, default=1024)
    args = p.parse_args()
    root = Path(args.output_dir); root.mkdir(parents=True, exist_ok=True); os.chmod(root, 0o700)
    key = os.environ['OPENAI_API_KEY']
    ledger = BudgetLedger(Path(args.ledger_path) if args.ledger_path else root/'budget_ledger.json', args.budget, args.budget, 'workplace_simulator_evaluator')
    recorder = InferenceRecorder(root/'inferences.json', ledger, 'workplace', 'simulator_evaluator')
    endpoint = os.getenv('OPENAI_BASE_URL', 'https://api.openai.com/v1').rstrip('/') + '/chat/completions'

    class Handler(BaseHTTPRequestHandler):
        stopped = False
        def log_message(self, *_): pass
        def reply(self, status, payload):
            data = json.dumps(payload).encode()
            self.send_response(status); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(data))); self.end_headers(); self.wfile.write(data)
        def do_POST(self):
            if self.path != '/v1/chat/completions' or not secrets.compare_digest(self.headers.get('Authorization', ''), 'Bearer '+key):
                self.reply(403, {'error': {'message': 'unauthorized endpoint'}}); return
            if type(self).stopped:
                self.reply(503, {'error': {'message': 'experimental proxy stopped'}}); return
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if length < 1 or length > 1000000: raise ValueError('request size limit')
                request = prepare(self.rfile.read(length), args.output_cap)
                request['model'] = 'gpt-4.1-mini'
                record, started = recorder.start('gpt-4.1-mini', 'simulator_or_evaluator', request, args.output_cap)
            except BudgetExceeded:
                type(self).stopped = True
                (root/'budget_stopped').write_text('reservation rejected before submission\n')
                self.reply(429, {'error': {'message':'experimental budget exhausted'}}); return
            except (ValueError, KeyError, json.JSONDecodeError):
                type(self).stopped = True
                (root/'guard_stopped').write_text('request rejected before submission\n')
                self.reply(400, {'error': {'message':'experimental request guard rejected request'}}); return
            try:
                encoded = json.dumps(request).encode()
                upstream = urllib.request.Request(endpoint, data=encoded, headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'}, method='POST')
                with urllib.request.urlopen(upstream, timeout=120) as response:
                    result = json.loads(response.read())
                recorder.finish(record, started, result)
                self.reply(200, result)
            except Exception as exc:
                recorder.finish(record, started, error=exc)
                type(self).stopped = True
                (root/'provider_error').write_text(type(exc).__name__+'\n')
                self.reply(502, {'error': {'message':'upstream inference failed'}})

    HTTPServer(('127.0.0.1', args.port), Handler).serve_forever()


if __name__ == '__main__': main()
