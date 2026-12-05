# Attendance parsing diagnosis

This analysis uses only the existing frozen traces and isolated deterministic fixtures. No model, simulator or external service was called. It does not change the production runtime or the official scores in the [attendance retry report](POST_REFACTORING_ATTENDANCE_RETRY_20261205.md).

## Key finding: incompatible read and parse result shapes

The live workplace `read_file` action returns `{'path': ..., 'content': ...}` as its action value ([implementation](../../adapters/workplace/docker_backend.py)). Ordinary action bindings contain an execution-result envelope around that value. `parse_csv_table` unwraps the outer completed-result envelope but then requires its value to be a string; it does not extract `content` from the file-result object ([implementation](../../adapters/workplace/table_processing.py)). Consequently, passing a valid binding to a completed live `read_file` directly to the parser fails with `ValueError: bounded CSV text required`.

The previous configured attendance demonstration used `FixtureBackend`, whose `read_file` returns the file text directly as its action value ([fixture](../../experiments/offline_workflow_evaluation.py)). Its successful 14-step oracle is valid for that fixture, but it did **not** verify compatibility between the actual workplace `read_file` output and `parse_csv_table`. This is a concrete integration and fixture-fidelity gap; it does not establish that correcting it would make the autonomous task succeed.

Before the correction, synthetic deterministic tests reproduced the live-shaped rejection, fixture-shaped success and the separate failure when literal CSV was supplied as a binding identifier. Eighteen selected tests passed with network access disabled. The [updated tests](../../tests/test_attendance_interface_diagnosis.py) now cover the corrected behavior. These tests show deterministic behavior, not autonomous reliability.

## Reactive trace

* Inference 8 selected `parse_csv_table` with the exact existing `workplace:action_8` binding and the four expected attendance headers. The binding contained `{'status': 'completed', 'value': {'path': ..., 'content': ...}, ...}`. Timeline events 38–39 show the resulting `bounded CSV text required` error. The exact binding ID and attendance header were present in the recorded decision prompt. This is the observed live read/parse interface mismatch, not an inaccessible binding.
* Inference 10 passed a 390-character literal CSV string as the `binding` argument, with a roster schema. Timeline events 42–43 record `KeyError`. The parser expects the exact identifier of a visible binding, not CSV text in that argument. This is a separate argument-selection error; the trace does not determine whether model reasoning or interface wording caused it.
* The agent made one inspection call and then spent remaining decisions on individual exact calculations. It did not execute a grouped table operation or produce the workbook before its 18-call budget expired.

Evidence: private R `inferences.json` entries 8 and 10 and `trajectory.json` timeline events 38–43 under `results/post_refactoring_stage2_retry_20261205/runs/hr-check-attendance-multiple-days-department-with-chat/R/`.

## Procedural trace

* Planner inference 5 used unqualified strings `attendance_csv` and `april_roster_csv` as binding identifiers. The runtime looked up exact IDs and produced `KeyError` for both parse actions (timeline events 42–43 and 48–49). The prompt contained the qualified attendance binding ID. Treating an unqualified local name as an exact ID was an observed argument-selection or contract-usability failure; the precise cause is unknown.
* Planner inference 7 retried with the qualified bindings `workplace:attendance_csv` and `workplace:april_roster_csv`. Both resolved, but each contained a completed live file-result object with `path` and `content`, producing `bounded CSV text required` (events 50–53). Thus qualification fixed lookup but exposed the separate read/parse shape mismatch.
* The next plan used semantic interpretation to extract strings from those objects. One attendance extraction failed with `JSONDecodeError` (semantic inference 9); the roster extraction returned valid structured JSON (inference 10), and the subsequent `parse-roster-text` action succeeded (events 54–55). Its resulting table had 17 rows and matched the previously recorded historical roster; this is a limited comparison, not independent proof of every current reply's meaning.
* The planner continued with further attendance-text extraction and parsing plans. One later interpretation returned a JSON string rather than the expected response object and the step recorded an `AttributeError` (inference 13). At the soft deadline, the attendance table was unresolved, no grouped aggregation or requested workbook was produced, and the task remained active. Plan-validation errors and additional replanning were also recorded. The semantic extraction attempts add model-dependent failure opportunities but do not prove that a deterministic parser correction alone would resolve all later failures.

Evidence: private P `inferences.json` entries 5–13 and `trajectory.json` timeline events 42–55 and `agent_state.__skills__.errors` under `results/post_refactoring_stage2_retry_20261205/runs/hr-check-attendance-multiple-days-department-with-chat/P/`. Raw prompts, source rows and operational observations remain private.

## Recommended next correction

First align the isolated file fixture with the actual `read_file` output contract and add a complete configured-workflow regression using that shape. Then consider the smallest deterministic integration fix: allow the CSV parser to accept the explicitly recognized authorized `read_file` result shape and extract its bounded `content` field, or provide an equally exact existing field-reference path. Preserve binding authorization, source provenance, CSV size and schema checks, and reject arbitrary unrelated objects. Clarify that `binding` takes an exact visible binding ID and document procedural `$output` references. These are proposals, not changes implemented by this diagnosis.

Run the complete configured workflow and authorization/invalid-input tests after any correction. Only a separately frozen live retest can establish whether autonomous models select and use the corrected flow; do not infer benchmark improvement from the deterministic reproduction.

## Subsequent deterministic correction

The parser now accepts a binding containing CSV text or the exact `{path, content}` file-result shape, after unwrapping an ordinary completed action result. It consumes only the content already in the authorized binding and never reopens the path. The fixture now returns the live file-result shape and applies the live file-size limit. The original configured attendance test failed after fixture alignment and before the parser correction; after the correction, the 14-step configured workflow completed with zero model calls and all 18 department metrics verified. The parser still rejects unrelated object shapes, inaccessible bindings, oversized content and invalid schemas. This is deterministic compatibility evidence, not an autonomous benchmark retest.
