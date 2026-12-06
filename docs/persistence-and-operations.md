# Persistence and operations

The separate experiment repository contains an optional Temporal prototype. It is not the workplace execution backend and is not included here.

## Setup and a deterministic example

Create a Python 3.10 or later environment and install the package:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install .
```

Workplace integrations require the `workplace` extra and browser integration also needs a compatible browser. See [integrations and evaluation](integrations-and-evaluation.md) for testing and external benchmark dependencies. The deterministic example below makes no model call and no external request:

```python
from tulga.runtime.unified import Action, ActionRegistry, TaskRuntime

registry = ActionRegistry()
registry.register(Action('double', lambda x: x * 2, {'x': 'int'}, 'int'))
runtime = TaskRuntime(registry)
runtime.create_task('Double a number', task_id='demo')
runtime.create_binding('demo', {'id': 'answer', 'name': 'answer', 'data_type': 'int'})
runtime.execute_action('demo', 'double', {'x': 21}, output_binding='answer',
                       idempotency_key='demo:double')
assert runtime.retrieve_binding('demo', 'answer').value == 42
runtime.complete_task('demo', outputs=['answer'])
runtime.save('results/example-snapshot.json')
```

[`workflows.demo_feedback`](../tulga/workflows/demo_feedback.py) is a larger deterministic example using a simulated messenger and spreadsheet. It writes a report and snapshots under `results/`; it does not send real messages.

## Save, restore and inspect

`TaskRuntime.save(path)` writes versioned JSON through a temporary file, flushes it and atomically replaces the target. The snapshot contains frames, active and archived bindings, observations, receipts, beliefs, transitions, agent state and optional artifact-store configuration. `TaskRuntime.load(path, registry)` restores state, but Python action functions and external clients are not serialized: supply a compatible registry. The execution host and workplace bridge use `save`/`restore(path, client, backend)`; backend state is saved and restored when the backend exposes the corresponding snapshot methods. Restoration checks some recorded frame and pending-event relationships, but cannot infer whether an external effect occurred.

Artifact configuration records a filesystem root. Ensure both the snapshot and the referenced artifact files are available at the expected location after restart; moving a JSON file alone is not a portable backup. The filesystem and external services are not part of an atomic snapshot. The runtime does not guarantee recovery if it crashes between an external side effect and the corresponding durable receipt.

Inspect a trusted snapshot with:

```sh
.venv/bin/python -m runtime.unified.inspect results/example-snapshot.json
```

The inspector is read-only but prints state, binding values and event records. Treat its output as sensitive. `StatefulAgent.inspect()` and `WorkplaceEventAgent.inspect()` expose additional state in process; [`SnapshotViews`](../tulga/runtime/unified/storage.py) separates logical current-state and history views without providing a separate database.

## Security and operating limits

- Keep credentials in environment or a dedicated secret manager; avoid logging environment dumps, authorization headers or raw HTTP requests. [`redaction.py`](../tulga/runtime/unified/redaction.py) is best-effort diagnostic redaction, not a complete security boundary.
- Raw snapshots, artifact values, browser storage and old traces may contain service credentials or private data. Restrict access; snapshots are not encrypted. `results/` and `.env` are excluded from Git, but ignored files still require backups and access controls.
- The workplace Docker and browser adapters are benchmark prototypes. Endpoint restrictions, caller-provided authorization labels and a restricted Python interpreter do not provide production isolation or a complete IAM system.
- A receipt, restored browser storage or a successfully executed tool is not proof of exactly-once external delivery or semantic task completion.

See [credential and diagnostic handling](operations/SECURITY_REMEDIATION.md) for the limits of historical audits and redaction.
