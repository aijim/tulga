# Operation contract simplification: offline evaluation

This candidate addresses the concrete failures in [the post-CSV-fix attendance retest](POST_CSV_FIX_ATTENDANCE_RETEST_20261205.md). No paid inference or external-service call was made. Historical traces, official scores and prior source checkpoints remain unchanged. The prepared live retest must not run until this implementation and its estimated cost have been reviewed.

## Diagnosis and changes

* CSV headers and explicit schema keys now both have surrounding whitespace stripped, without case folding. Equivalent raw and normalized keys are accepted; empty names, normalization collisions and duplicate JSON keys are rejected. Missing and unexpected schema keys are reported alongside available normalized headers. Source content is not changed. Existing size, row, type, binding visibility and authorization checks remain in force. CSV failures occur before output publication.
* Derived division now supports `unit_divisor`, a positive integer defaulting to 1, with the explicit formula `numerator / (denominator * unit_divisor)`. The operation still uses exact decimal arithmetic and half-even rounding to 0–12 places. Legacy `scale` retains its original additional-divisor semantics, but may not be combined with `unit_divisor`. Invalid fields and precision receive actionable errors. No generated expression or Python code is evaluated.
* The recorded failed fractional `scale` is rejected rather than silently reinterpreted: 1/60 as a multiplier and 1/60 as a divisor are materially different operations. The explicit equivalent for converting total minutes per day to hours is `unit_divisor: 60`.
* CSV schema errors, selected grouping/column errors and division errors now identify the problematic parameter and available alternatives or constraints. Unknown CSV bindings report that an exact visible binding ID is needed, without echoing literal data. Existing exception/event representations are reused; this is not a new structured-error subsystem. Validation before a table result is published is distinct from an uncertain external mutation.

Basic automatic CSV schema inference was investigated but not added. The current table model requires explicit `string`, `integer` and `decimal` types, and no existing bounded inference policy resolves ambiguous identifiers, leading zeros, decimal precision or missing values. A guessed schema could silently change data meaning. An explicit schema remains required; inference is a separate future design choice.

## Repeated decisions

In the recorded reactive run, inference 9 saw the original CSV-schema error. Inferences 10–17 also saw one to eight duplicate-action warnings, yet all nine later decisions supplied the same action and argument signature. The records establish visibility and repetition, not why the model failed to adjust. The old guard prevented re-executing the failed action, but did not stop subsequent inference calls.

The reactive loop now blocks after two consecutive identical decisions rejected by that existing guard: the initial failed call plus at most two duplicate proposals. A changed valid decision can still run, and snapshot restoration preserves the counter. The guard remains conservative for external mutations with uncertain effects; a duplicate rejection is not described as a newly executed operation. This is a bounded control change, not evidence that the model will correct its decisions.

## Offline verification

The [replay script](../../experiments/replay_attendance_contracts.py) loads the existing private R inference 8 and P inference 8 and their saved source objects into isolated local runtimes. The exact recorded CSV arguments now parse 170 rows. The recorded fractional scale is rejected with a diagnostic; an explicit `unit_divisor` of 60 produced 17 values verified independently using `Decimal` and 12-place half-even rounding. The script emits only aggregate metadata and makes zero model calls. Private traces are needed to reproduce it and are not committed.

The configured 14-step attendance workflow completed using the new explicit divisor contract, zero model calls, six department rows and all 18 independently checked department metrics. It preserves the recorded source and uses no host-side intermediate processing. This is configured oracle execution, not autonomous benchmark success.

A full discovery run completed **359 tests, with one opt-in paid-model test skipped**. Python socket connections were disabled in test processes; the local Temporal prototype server used loopback and emitted version warnings and an intentionally simulated failure, but the suite passed. After updating the configured oracle to use `unit_divisor`, a focused 12-test rerun and the recorded-argument replay also passed. Focused coverage includes normalization collisions, missing and unexpected columns, decimal conversion, legacy compatibility, malformed division, authorization, source preservation, bounded repeat handling and restoration. No provider usage or benchmark improvement is implied.

## Contract audit and remaining limits

| Area | Evidence and decision |
| --- | --- |
| CSV and table schema | Fixed the observed asymmetric whitespace handling. Types remain explicit and output uses normalized names. |
| Division | Added explicit divisor semantics, retained `scale` for compatibility, and clarified rounding. Fractional multiplier semantics are not inferred. |
| Grouping | Unknown or duplicate columns now identify supplied and available names; unsupported aggregate functions list supported choices. |
| Exact arithmetic | Existing `calculate_exact` already accepts the observed `division` alias and documents decimal strings and rounding; no new arithmetic engine was added. |
| References | CSV lookup now reports that a visible binding ID is required. General reference syntax and authorization remain unchanged; scope failures remain permission errors. |
| Artifacts and procedures | Existing authorization, integrity checks, dependency validation and recovery are retained. Some other procedure and artifact errors remain terse; no broad speculative rewrite was made. |
| JSON contracts | Table action specifications remain bounded JSON strings because changing public action contracts would require a wider migration; this remains a usability limitation. |

The production diff is 50 added and 17 removed lines across the three changed runtime/adapter files, before documentation, tests and experimental scripts. It adds no controller, planner, dependency or new storage layer. The reactive stop policy is a behavior change: a task that repeats an already-failed decision twice consecutively will block rather than spend the remainder of its call budget; it can still accept a corrected decision before that threshold.

## Proposed paid retest

Run only the official attendance task under R and P, using the same `gpt-6.2-sol` medium-reasoning agent, `gpt-4.1-mini` NPCs, pinned image and instruction hashes, 18 agent calls, 330-second soft deadline, metered NPC/evaluator proxy, and prior authorization boundaries. Do not provide the configured oracle. Compare H with the preserved earlier H run, noting changed code, stochastic replies and execution-interface differences. Check the source and department rosters, all 18 output metrics, requested filename/columns, official score, completion and first consequential error.

The immediately preceding R/P attendance runs estimated $0.43453 and $0.40351 for agent inference plus about $0.00373 for simulator calls; roughly $0.85 is a historical estimate, not a quote or ceiling. Changed decisions, retries, failed requests and actual pricing can change charges. The existing conservative ledgers contained $6.7144 agent-side including the $1 earlier-usage allowance and $0.0073 simulator-side at last observation. Proposed remaining safeguards retain the combined $12 estimated reservation cap ($10 agent including prior reservations, $2 simulator/evaluator), with cumulative $4 per attendance mode, and stop on the first guard, provider, recording or initialization failure. Reservations are not invoices or an account-wide hard billing limit. No live run has been launched under this protocol.
