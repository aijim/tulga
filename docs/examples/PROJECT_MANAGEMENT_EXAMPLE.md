# Project-reporting application example

`examples/project_reporting.py` defines a reusable configured-workflow factory. It collects progress, blockers and next steps from a caller-provided set of contributors, interprets replies into a Markdown report and writes the report through the registered `write_file` capability. An optional `previous_report_path` adds a registered `read_file` step and passes the prior report alongside current replies for interpretation. The project, people, authorized contacts, deadline, report location and prior path are inputs; there are no benchmark-specific values or automatic skill learning.

```python
from tulga.examples.project_reporting import project_report_workflow

# agent is configured with a workplace backend and credentials by the host.
task = agent.execute(
    'Collect project progress and produce a report',
    project_report_workflow,
    inputs={'project': 'Apollo', 'people': ['Alice', 'Bob'],
            'deadline': '2027-01-15T17:00:00+00:00',
            'output_path': '/workspace/report.md',
            'previous_report_path': '/workspace/last-report.md'},
    contacts=authorized_contacts,
    budget=8,
)
agent.advance(snapshot='private/project.snapshot.json')
# Poll the messaging integration and call observe() for each correlated reply.
# Restore the snapshot after process restart, then advance again.
```

The existing collection skill can wait independently and its timer bounds collection. The current interpreter deliberately rejects incomplete collections, including nested ones: at deadline, missing replies do not automatically yield a partial report. The host needs an authorized fallback or a later configured procedure; this example does not assert unattended completion over multiple days. The `read_file` capability requires the previous report to be available in the authorized workspace; service discovery/download, permissions, retention, freshness checks and publishing are application integration responsibilities. A practical UI also needs authentication, project/recipient setup, task and deadline status, missing-response alerts, review/approval of external communications and reports, and an operator-controlled resume/cancel path. A durable service must own polling and protect snapshots and artifact storage.

The example is a validated configuration, not a demonstrated live multi-day application. No automatic project history retrieval, cross-project authorization, delivery guarantee or user interface is implemented.

## Host-operated application

`examples/project_app.py` wraps the workflow with `ProjectReportingApp.start`, `restore`, `advance`, `deliver_observation`, `status`, `results`, and approved report delivery. Initial contributor requests require a caller-provided approval flag and authorized contact mappings. The host must provide an authenticated messaging/file backend, persist and protect the snapshot and artifact directory, poll for replies and deliver correlated observations. It must present the report for review and obtain separate delivery approval before invoking a trusted delivery callback. The callback returns its receipt to the host, which must persist it; this example cannot guarantee exactly-once delivery or reconcile an interruption after a message is sent.

Separate-process regression tests start the configured workflow, persist it, and restore it in a new Python process. They exercise two replies, report creation and approved delivery. A separate deadline case restores after the deadline, reports the task as incomplete and confirms a late response does not resume the cancelled request. These tests use a simulated messaging backend and synthetic interpreter; they are not evidence of live multi-day reliability.

For a host using the application wrapper:

```python
from tulga.examples.project_app import ProjectReportingApp

app = ProjectReportingApp.start(
    agent, 'private/project.snapshot.json', 'weekly-report',
    inputs=workflow_inputs, contacts=authorized_contacts, approved=True,
)
app.advance()
# The host polls its authenticated messenger and calls:
app.deliver_observation(execution_id, {'status': 'completed', 'value': reply})
# After a process restart, rebuild the authorized model and tools and call:
app = ProjectReportingApp.restore('private/project.snapshot.json', 'weekly-report', model, tools)
app.advance()
# Following review and separate approval, send_fn must use authorized transport.
receipt = app.approve_and_deliver('project-owner', send_fn, approved=True)
```
