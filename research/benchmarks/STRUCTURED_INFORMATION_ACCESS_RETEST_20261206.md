# Structured information access retest — 2026-12-06

All three content-dependent synthetic tasks completed correctly. Each model selected `task:table`, supplied a valid inspection request on its first attempt, received the result in the next recorded model input and answered correctly. This is one run per task, with a scripted producer step; it is not an official benchmark or evidence of general autonomous reliability.

The approved implementation and offline evidence were committed at `795278a`; the [pre-inference manifest](../../benchmarks/manifests/demand_driven_access_retest_20261206.json) was committed at `a9d174a`. It freezes the model (`gpt-6.2-sol`, medium reasoning), question text, fixture, executable hashes, budget and stopping rules. The earlier three-call [diagnostic](DEMAND_DRIVEN_ACCESS_PROBE_20261206.md) and its raw records remain unchanged. No production changes were made during this retest.

## Results

| Question | First operation and arguments | Information returned | Independent answer check | Classification |
| --- | --- | --- | --- | --- |
| Team 09 attendance | `inspect_binding`, binding `task:table`, `filter`, `{"field":"department","equals":"Team 09","limit":17}` | One matching row, 63 days | “63 attendance days” is correct | First-attempt success |
| Total attendance | `inspect_binding`, binding `task:table`, `aggregate`, `{"operation":"sum","field":"days"}` | Deterministic sum, 1,071 | “1,071 attendance days” matches an independent sum | First-attempt success |
| Explain trend | `inspect_binding`, binding `task:table`, `rows`, `{"limit":17}` | All 17 rows, marked complete | Increase of 7 per team; 7–119; independently verified | First-attempt success |

Each task used two live model decisions and no recovery attempt. Thus the runs do not demonstrate autonomous recovery from invalid arguments. No `$ref` object was selected in these tasks: the inspection operation accepted an existing binding ID as its ordinary `binding` argument. The model did select the relevant existing binding, and the aggregate executed deterministically inside inspection. The filter transferred one relevant row; the trend query returned all 17 rows, a reasonable amount for assessing the complete pattern in this small table. The evidence does not establish what the model would select for a much larger table.

The initial live requests omitted the table rows; the specific question itself named Team 09. For each task, the next recorded request included the successful inspection result in its history before the final answer. The result, argument and answer checks used the independent recorded source table rather than evaluator answers. In each task's private `guard_journal/inferences.jsonl`, lines 3–4 contain the first live request and decision, and lines 5–6 contain the next request, including the inspection result, and final response. Full requests, operation results, snapshots and the independent verification are preserved under ignored `results/demand_driven_access_retest_20261206/`.

## Usage and cost

| Task | Live calls | Input | Cached input | 30-minute cache writes | Output | Estimated USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Team 09 | 2 | 3,663 | 1,046 | 2,611 | 57 | $0.0072141 |
| Total | 2 | 3,590 | 2,092 | 1,492 | 53 | $0.0044812 |
| Trend | 2 | 4,105 | 2,092 | 2,007 | 82 | $0.0060587 |
| **Total** | **6** | **11,358** | **5,230** | **6,110** | **192** | **$0.017754** |

Recorded reasoning tokens were zero. The estimates use the prior diagnostic's assumptions of $2/million uncached input, $2.50/million 30-minute cache writes, $0.10/million cache reads and $10/million output. Actual billed cost is unknown. The conservative settled reservation ledger totaled $0.11646; the predeclared maximum was $0.50 per task and $1.50 overall. No simulator or evaluator calls occurred.

## Interpretation and limits

The originally recorded rows specification is now valid for a recognized table, and the model used valid aggregate option names in this retest. The original failures and current successes are consistent with the improved interface helping, but do not isolate its causal effect: these are single stochastic runs and the decision limit changed from three to five. All current tasks happened to finish in two decisions, so the larger limit was not needed in these runs. The changed contract and runtime behavior were also both visible to the model; their separate effects are unknown.

## Candidate presentation policy for an autonomous attendance task

Use the existing reactive mapper and scoped inspection infrastructure as the base for a **small, separately reviewed experimental mapper**:

1. Retain the original goal, constraints, history, operation contracts, execution results and task-local reference identities, with existing authorization and version checks.
2. Present complete manageable values normally. For a large authorized table, expose its binding identity, logical table shape, column schema, row count, acquisition provenance and an explicit partial-view notice. Derive structural facts from the validated table and provenance from execution records; do not generate semantic descriptions with an extra model call or claim that recorded descriptions are verified facts.
3. Keep the complete source accessible through the existing inspection and deterministic table actions. Let the agent choose whether to filter, aggregate or inspect, without mandating a reference or changing the underlying information store. Preserve already retrieved results in normal history.
4. In a separately frozen attendance run, independently check the requested workbook and all department metrics; record inspection requests, references, exact computations, failures and total cost. Do not provide the configured oracle plan to the model.

This is a proposal, not a production change. Thresholds, metadata derivation for artifact-backed values and the adequacy of the existing string-encoded options need review. The broader type system, alias normalization, typed inspection schemas and specialized query operations remain future candidates.
