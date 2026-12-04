# Workplace state-context audit

The input is the five frozen W2+ traces: 102 planner invocations and two image-model invocations. The locally tokenized component estimates are in `results/workplace_state_audit/calls.csv`; they use `cl100k_base`, count serialized components separately, and are not provider-billed component counts or strictly additive. The provider reported 1,177,766 input tokens across all calls. The frozen comparison had different nominal budget accounting for W0+ and W2+.

| Prompt component | Estimated tokens over planner calls |
|---|---:|
| Binding views | 398,597 |
| Local action history | 222,407 |
| Runtime lifecycle history | 168,386 |
| Capability definitions | 156,162 |
| User interactions | 28,349 |
| Instructions | 28,764 |
| Root goal | 12,786 |
| Policy | 5,508 |

The 102 planner calls are all labeled action planning; 10 selected binding inspection, of which three failed, and two vision calls interpreted pages. A retrieval call is not automatically avoidable: the relevant content may have been absent from the partial view. The traces do not establish that an LLM was invoked just to resolve a binding, validate a slice, or schedule a task. Tool selection and visual interpretation are semantic decisions; execution, reference resolution and validation already run in code.

Runtime histories contain 1,006 suspension, 1,006 resumption, 906 binding-resolution and 102 frame-creation entries across the saved prompts. These are repeated bookkeeping alongside binding views and local action history, not 3,020 unique events. A conservative projection retains unknown, pending, failed, invalidated and unstructured events, but omits completed delegated-action bookkeeping when the corresponding binding is visible. A same-trajectory offline replay estimates 1,182,767 to 1,005,006 local-tokenized prompt tokens, a reduction of 177,761 (15.0%); estimates are not billed totals and do not include any change in decisions or extra retrieval. The archived history and complete observations remain stored. This does not establish context sufficiency or net savings during live execution. The root goal is also repeated within user interactions, but is retained here because other user messages can carry confirmations and changed requirements. Local action history is retained because tool arguments, failures and communication can convey facts not represented by result bindings.

The working inspection interface now gives actionable bounds during validation and distinguishes missing text paths. Three live replays of frozen W2+ prompts changed only the inspection description. The model selected `read_file` in two and `complete` in one; none selected an inspection, and the alternatives were not executed. They therefore do not demonstrate successful repair, improved retrieval, or task correctness. Original prompts and responses are preserved under `results/workplace_state_audit/inspection_replay/`.

## Information ownership

Task goals and constraints are authoritative in frames; structured results and artifacts in bindings; pending requests and timeouts in execution records; user instructions, confirmations and unstructured observations in retained interaction history and the observation archive; execution events in the archive. Projection is a view and does not mutate the store. Relevant failed actions, unresolved requests and facts without safe structured representations remain visible. No semantic summary is substituted for raw evidence. Archive lookup remains available under the existing interface.

## Survey evidence

The rendered original shows tallies and handwritten labels. Coke has a group of five, an isolated mark beside `(diet)`, and three other marks; whether the diet mark is a separate category requires interpretation. Apple Juice has three visible vertical marks and a crossing line, making its intended tally ambiguous. `Vita Coco +1`, `Talking Rain`, and `milk` appear below the printed rows; the latter two have no visible counts. These are visual observations, not confirmed ground truth.

W0+ vision reported the ambiguities but wrote five printed rows only (Coke 9, Sprite 4, Mountain Dew 6, Apple Juice 4, Orange Juice 2); the handwritten additions were omitted. W2+ made a second visual call, split Coke into Coke 8 and Diet Coke 1, and wrote Vita Coco 1 plus two blank labels; the second vision response had described the Vita Coco association as unconfirmed. Both produced CSV files, and both received 1/5 official points. The trace shows semantic choices and omissions between vision output and structured rows; the evidence does not independently establish correct tallies for the ambiguous marks, nor identify the individual failed evaluator checkpoints. The task did not request an overall sum, so an aggregate calculation cannot be separately assessed from this trace. Rendered pages and full vision responses remain in the frozen artifacts.

## Remaining implementation limitations

The generic event scheduler can run independent siblings, but the workplace driver retains a single active frame and cannot yet resume another workplace frame while one waits. The frozen comparisons used an opt-in timeout. A deterministic regression now demonstrates timeout followed by an alternative lookup without repeating the request, but it does not establish model reliability or real-service recovery. External side effects are not exactly-once. A portable artifact snapshot remains a separate limitation.

A separate live Sol timeout exercise used a controlled in-process backend: the model issued one request, the zero-duration timer fired, and the model chose the available notes lookup and completed. It did not repeat the request. This demonstrates model-driven fallback in that controlled scenario, not actual workplace-service recovery or sibling scheduling. The prompt, output, events and snapshot are in `results/workplace_state_audit/timeout_live/`.

The working projection received an additional preservation guard after the state-context regression was frozen: bookkeeping events containing extra fields are now retained rather than assumed redundant. The frozen evaluation uses the earlier projection. All observed W2+ bookkeeping event shapes in the offline replay have the expected fields, but the guard is required for future events with additional data. The working inspection validator also rejects negative path indexes early; this post-freeze fix is not part of the live regression.

After freezing the live comparison, the working workplace driver gained a deterministic guard against resending an identical action with identical arguments in the same frame after it has timed out. It returns an actionable failed tool result and lets the planner choose an alternative; the blocked request is not sent externally. This is intentionally conservative and does not yet offer an explicit authorized retry override. It is covered by a deterministic test but was not present in the frozen regression or held-out comparison.

The equipment task's evaluator and source-price discrepancy should be assessed separately from context projection; see `WORKPLACE_FAILURE_ANALYSIS.md`. A checkpoint mismatch alone is not proof that a bounded view omitted a needed fact.

The working driver now enables a configurable 120-second timeout by default; callers may explicitly pass `None` for no timeout. This default and the duplicate-request guard postdate the frozen live runs. The live fallback experiment used a zero-second timeout and a controlled backend, not this default against a workplace service.

In the five-task state-context regression, the survey exhausted its 25-unit budget after two vision calls before writing its CSV and scored 0/5. The spreadsheet-merge run reported 17 records and no upload, but scored 1/3. Its `write_spreadsheet` arguments contain 20 row arrays including blank/metadata rows, compared with 18 arrays in the W2+ run that scored 3/3. These observations establish different execution and artifact contents; the recorded scores do not establish whether the projection caused either failure or which workbook detail caused a checkpoint to fail.

The workplace sibling-scheduling blocker is concrete: `WorkplaceAgent` has one `next_message`, and `HierarchicalTauAgent` appends incoming tool results to `state.local_messages[state.active_frame]`. Switching frames while a result is outstanding could therefore attach evidence to the wrong local history or overwrite an unconsumed result. Safe support requires persisted per-frame result queues, correlation-based frame selection, and explicit browser-session ownership; the working driver has not been changed to pretend this is solved. The general `EventManager` sibling test exercises a different driver and cannot establish workplace concurrency.

A post-freeze defensive check now rejects an ordinary delegated tool message if its recorded owner is not the active task frame, before appending it to local history. This prevents silent cross-frame attribution in that path and has a deterministic regression test. It does not provide the missing per-frame message queues, browser ownership or independent workplace scheduling.
