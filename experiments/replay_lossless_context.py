"""Replay saved sanitized τ² contexts offline; never invokes a model or service."""
import argparse
import csv
import json
from pathlib import Path
from types import SimpleNamespace

import tiktoken
from experiments.lossless_context_dedup import deduplicate, restore_context


def run(source, output):
    encoding = tiktoken.get_encoding('o200k_base')
    rows = []
    for mode in ('full_history', 'compact_optional'):
        path = Path(source) / ('0_' + mode + '.json')
        record = json.loads(path.read_text())
        snapshot = record['runtime_snapshot']
        all_bindings = {b['id']: b for b in snapshot['bindings'] + snapshot['archived_bindings']}
        for index, call in enumerate(record['calls'], 1):
            original = call['actual_prompt']
            ids = {b['id'] for b in original.get('bindings', []) if isinstance(b, dict) and 'id' in b}
            scopes = {all_bindings[bid]['scope'] for bid in ids if bid in all_bindings}
            # Saved prompt visibility plus original binding scope are used as
            # historical evidence; final archived state alone is not active scope.
            def lookup(bid):
                if bid not in ids or bid not in all_bindings:
                    raise PermissionError('binding was not visible')
                data = all_bindings[bid]
                if len(scopes) != 1 or data['scope'] not in scopes or data.get('storage') != 'inline':
                    raise PermissionError('historical scope or raw value unavailable')
                return SimpleNamespace(**data)
            projected, changes = deduplicate(original, lookup)
            restored = restore_context(projected, lookup)
            a = json.dumps(original, ensure_ascii=False, default=str)
            if json.dumps(restored, ensure_ascii=False, default=str) != a:
                raise AssertionError(f'exact serialized context check failed: {mode} call {index}')
            b = json.dumps(projected, ensure_ascii=False, default=str)
            at = len(encoding.encode(a)); bt = len(encoding.encode(b))
            rows.append({'source_condition': mode, 'call': index, 'provider_input_tokens': (call.get('usage') or {}).get('input_tokens', ''),
                         'full_estimated_tokens': at, 'deduplicated_estimated_tokens': bt, 'estimated_tokens_saved': at-bt,
                         'full_utf8_bytes': len(a.encode()), 'deduplicated_utf8_bytes': len(b.encode()),
                         'removed_payloads': len(changes), 'event_payloads': sum(x['path'][2]=='event' for x in changes),
                         'action_payloads': sum(x['path'][2]=='result' for x in changes),
                         'information_equivalence': 'exact restoration passed',
                         'source': str(path) + '#/calls/' + str(index-1) + '/actual_prompt'})
    out = Path(output)
    if out.exists():
        raise ValueError('refusing to overwrite replay results')
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    return rows


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--source', required=True); p.add_argument('--output', required=True); a = p.parse_args()
    results = run(a.source, a.output)
    for condition in ('full_history', 'compact_optional'):
        selected = [r for r in results if r['source_condition'] == condition]
        print(condition, 'calls', len(selected), 'estimated tokens before/after',
              sum(r['full_estimated_tokens'] for r in selected), sum(r['deduplicated_estimated_tokens'] for r in selected),
              'payloads removed', sum(r['removed_payloads'] for r in selected))
