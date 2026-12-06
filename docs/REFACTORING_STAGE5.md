# Stage 5: event-driven execution reliability

Stage 5 validates the existing runtime using fake backends and fake model responses. No production execution component was changed, and no paid inference or external service was used. These results concern deterministic runtime behavior, not autonomous decision quality or production durability. The baseline is the Stage 4 implementation at `342e228`; the Stage 5 additions are `tests/stage5_session_helper.py` and `tests/test_stage5_durable_execution.py`.

## Lifecycle and persistence boundaries

```mermaid
stateDiagram-v2
    [*] --> Active: create task / install workflow
    Active --> ExternalCall: execute authorized request
    ExternalCall --> Waiting: result and correlation recorded
    ExternalCall --> Uncertain: process dies after effect, before durable receipt
    Waiting --> Waiting: snapshot / restore
    Waiting --> EventRecorded: correlated observation accepted in memory
    EventRecorded --> Active: route and interpret
    Active --> Completed: calculate and write report
    Active --> Blocked: failed operation or invalid interpretation
    Waiting --> Blocked: timeout policy
    Waiting --> Cancelled: caller cancels
    Cancelled --> Cancelled: late result retained as evidence
```

`TulgaAgent.save` delegates to `ExecutionHost.save` and `TaskRuntime.save`. The host snapshots backend state where supported. `TaskRuntime.save` writes a temporary JSON file, flushes and fsyncs the file, and uses `os.replace`; it does not fsync the containing directory or atomically commit external effects. It is not a proof of power-loss or storage durability. With a snapshot path, `run_until_idle` saves around phases and the event manager can save after steps; the skill executor can execute several operations inside its phase before the next host save. An ordinary `observe` records the result in memory; it does not automatically save or provide a durable acknowledgement. A caller must save and arrange source redelivery if interrupted. Snapshot and artifact files may contain sensitive observations and backend state; they need host-controlled access and retention.

An execution receipt or a pending event present in a saved snapshot supports restoration; it cannot describe an effect that happened after the last snapshot but before the corresponding state was persisted. Nor is an external service automatically enlisted in the snapshot. The existing unknown-effect recovery guard applies when an invocation returns an identifiable failure; it cannot detect a process that died before recording any outcome.

## End-to-end fixture trace

The configured fixture uses the public `TulgaAgent`, the existing workplace composition and capability registry, a deterministic fake service, and fake model replies. All data and paths are synthetic and temporary.

1. The first process submits a collection workflow, sends two fake requests, records two pending executions and saves while waiting. An independent fsynced fixture log records the two simulated external effects.
2. A second process restores, delivers the two correlated replies in reverse order, rejects an identical duplicate, and saves before downstream processing.
3. A third process restores, interprets the replies via the shared neural boundary using fixed responses, calculates the exact integer total of 100 + 200 = 300, formats it using another fixed response, and writes an authorized fixture report. The test independently reads the report and checks its exact contents. It verifies three traced interpretation invocations, task completion, and only two request effects.

This is a configured workflow with simulated observations and model outputs. It is not a live integration or an autonomous benchmark.

## Failure and interruption matrix

| Scenario | Observed result and existing mechanism | Status / remaining concern |
| --- | --- | --- |
| Before a request | A snapshot taken before sending restores and produces exactly two fixture requests. `test_restore_before_send_executes_requests_once` | Verified in this controlled schedule; not a general exactly-once guarantee. |
| Effect before recorded receipt | The fixture fsyncs one effect and immediately exits with code 31. The earlier snapshot has no receipt or pending execution and looks like the pre-send snapshot. `test_crash_after_external_effect_before_receipt_is_unresolved` | **Unresolved:** a naive restore can send again. The test deliberately does not replay the uncertain request. A durable intent/identity plus external idempotency or explicit reconciliation is a candidate design, subject to service support and owner review. |
| Wait and restore | Saved waiting requests restore across processes and resume after correlated results. `test_full_workflow_across_three_process_boundaries`; `test_multiple_waits_survive_distinct_processes` | Verified for saved snapshots and fake backends. |
| Reply received, then interruption | An accepted reply saved before downstream processing survives a restart; an accepted but unsaved reply disappears when restoring the previous snapshot, and the fixture must redeliver it. `test_unpersisted_received_results_require_redelivery` | **Partial:** acknowledgement is in-memory, not a durable delivery contract. Coordinate saving and source acknowledgement; closing the crash window requires a durable ingress protocol, not merely a different callback. |
| Duplicate and out-of-order replies | Reverse delivery is correlated by execution ID, an identical duplicate is not processed twice. The host code also rejects conflicting duplicates; that case was not separately injected in the new fixture. `test_full_workflow_across_three_process_boundaries`; `test_waiting_siblings_progress_out_of_order_restore` | Verified after retained state; duplicates across unsaved crash windows are not proven safe. |
| Multiple concurrent waits | Separate root tasks wait and restore; reverse observations retain the proper frame correlation. Existing tests also cover four waiting frames. `test_independent_tasks_wait_and_restore_without_cross_delivery`; `test_four_waiting_frames_restore_and_correlate_reverse_replies` | Verified for fixture schedules, not distributed concurrency or multi-process writers. |
| Deadlines and late events | An expired collection deadline prevents a send; timeout blocks semantic interpretation; late replies after timeout or cancellation are retained as late evidence instead of completing the wait. `test_expired_deadline_persists_and_does_not_send`, `test_timeout_fails_without_semantic_interpretation`, `test_timeout_is_correlated_and_late_reply_is_retained`, `test_cancellation_records_late_result_without_replaying_send`, `test_deadline_and_late_reply_after_process_restart` | Verified for those policies and simulated clocks/schedules. `ExecutionHost._poll` checks a returned terminal result before testing the deadline; do not infer an absolute event-arrival cutoff independent of polling order. |
| Invalid semantic result | A non-integer fake interpretation blocks execution while the original received observation remains retrievable. `test_invalid_interpretation_preserves_received_observation` | Verified for this invalid result; other provider and parser failure modes are not exhaustively covered. |
| Downstream failure | A fixture report-write failure blocks the task; the computed total is retained and the two requests are not repeated. `test_downstream_report_failure_does_not_repeat_completed_requests` | Verified for one attempt; recovery after a crash or ambiguous write still requires reconciliation. |
| Known pre-effect vs uncertain failure | HTTP 404 before writing preserves the destination and permits corrected arguments; an exception after a partial write is marked unknown and blocks retry. `tests/test_download_effect_recovery.py` | Verified in-process and for saved recorded outcome; does not cover an unrecorded process crash. |
| Invalid/missing state | Malformed JSON is rejected without fixture effects. A syntactically valid snapshot with waiting frames but missing pending entries loads and remains unable to progress. `test_corrupt_snapshot_is_rejected_without_external_effects`; `test_inconsistent_pending_state_is_accepted_but_cannot_progress` | **Unresolved:** no general cross-component snapshot consistency check is established. Reject/report inconsistent state or offer explicit repair after defining invariants; do not invent missing external outcomes. A separate visual-document test covers one corrupted artifact case; missing artifacts and general repair are not established here. |
| Service unavailability | An injected downstream backend exception is captured as a blocked workflow while completed results remain. Poll exceptions are converted into failed results by `_poll`. | Verified for injected write failure; network outage, actual service semantics and durable receipt of failures remain unverified. |

## Guarantees and limitations

- **Logical correctness:** fixture tests demonstrate correlation, ordering independence, duplicate handling, cancellation, exact calculation and the checked final artifact under the tested conditions. A fake interpretation does not establish that a model would interpret a real reply correctly.
- **Persistence and recovery:** an explicitly saved snapshot restores the tested execution, information and waiting state. Acknowledgement, state transitions and external actions are not one transaction; saved state can lag in-memory progress. Atomic rename is not a complete disk or process durability guarantee. Existing snapshot version compatibility is covered by tests, not all historical state variants.
- **External-effect consistency:** a recorded known pre-effect failure can be retried; a recorded unknown effect is protected from blind retry. A process death after an effect and before recording it is **not protected by that guard**, because the durable state contains no uncertainty marker. Never assume a stale snapshot is safe to resume without reconciling this window. No exactly-once, durable-acknowledgement, transactional delivery, or production reliability claim is warranted.
- **State validation:** parse errors and unsupported snapshot versions are rejected, but well-formed cross-component inconsistencies can load. The tests document this behavior rather than silently fixing or fabricating state.

No production defects were changed during Stage 5. The effect/receipt window and inconsistent snapshot behavior are concrete limitations found by the new tests. Automatically fixing either would require decisions about external idempotency, persistence boundaries and recovery semantics; merely retrying would risk unintended effects.

## Future design tasks and debt

1. Define external-effect reconciliation for an interrupted operation: durable intent and stable operation identity, service-supported idempotency where available, explicit uncertain status and operator/adapter reconciliation. Assess crash windows and the atomicity of acknowledgement before choosing an implementation. Do not assume every external service supports idempotency.
2. Define versioned snapshot invariants and safe rejection/diagnostics for inconsistent pending executions, missing event subscriptions and missing artifacts. Specify migration and repair policy before changing restore behavior.
3. Define host-side durable event ingestion and acknowledgement/redelivery coordination; test crash points before and after saving and after acknowledgement.
4. Retain the current information lock until a separate prepared-input design covers literal versus reference distinction, atomic capture of stable authorized inputs, legacy nested JSON and binding IDs, execution-time authorization/freshness, and short-duration locking.
5. Stage 6 should inspect dense `ExecutionHost` / `SkillExecutor` coordination, backend controller hints, workplace compatibility arguments on the public facade, remaining maintained paths outside `invoke_neural`, legacy string references and operation contracts, package dependency minimization, and historical compatibility mechanisms. Existing mappings and safeguards must not be assumed universal.

## Test execution and scope

The focused Stage 5 suite and maintained offline regression suite are run with Python IPv4/IPv6 `socket.connect` blocked. The subprocess helper applies the same Python-level block. This is not an OS-level network namespace and does not automatically restrict arbitrary subprocesses; no real service is invoked by these fixtures. The optional Temporal prototype is excluded and the opt-in paid-model test is skipped. Tests use the existing project `.venv` and locally available pytest dependencies. See the validation results below for the exact counts. The added tests use temporary directories and do not save private records in the repository.

Final source results: **404 passed, 1 skipped, 1 warning, and 19 subtests passed** in the maintained suite; the focused Stage 5 file passed **10 tests**. The skipped test is the opt-in paid-model test; `tests/test_temporal_prototype.py` was excluded. The standard project environment does not have pytest on its own, so this run added the local pytest site-packages directory to the project interpreter's path. Reproduce in this environment with:

```bash
.venv/bin/python -c 'import sys,socket;sys.path.append("/home/shui/venvs/kora2/lib/python3.12/site-packages");o=socket.socket.connect;socket.socket.connect=lambda self,a: (_ for _ in ()).throw(OSError("offline")) if self.family in (socket.AF_INET,socket.AF_INET6) else o(self,a);import pytest;raise SystemExit(pytest.main(["-q","tests","--ignore=tests/test_temporal_prototype.py","--disable-warnings","--tb=short"]))'
```
