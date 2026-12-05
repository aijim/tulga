# Targeted workplace recovery correction — 2026-12-05

The procedural workbook regression previously ended blocked at 0/6 after a known failed download and an overbroad recovery guard. This change preserves the 12-run frozen comparison and changes neither benchmark rules nor artifact replacement semantics.

## Diagnosis and correction

`download_document` is registered as an external mutation because it writes a local destination. Previously, the skill executor classified all failed mutations as having uncertain effects, and `extend()` rejected every subsequent invocation of that action when uncertainty was set. The ownCloud broker checked the response status before reading or writing the destination. The observed HTTP 404 therefore supported a narrower conclusion: **this invocation failed before the destination write**.

A trusted capability can now raise `ActionExecutionError` with a verified `failed_before_effect` and error code. The existing skill outcome stores the effect status and code, and retains the existing `uncertain_side_effect` field. Only the explicit ownCloud `download_document` HTTP 404 response emits the structured pre-effect marker; a changed authorized invocation can then be considered by the existing bounded planner. An identical failed invocation is still rejected. Subprocess failures, write failures, timeouts and other HTTP failures do not receive this proof and remain conservative where the action can mutate state. The existing inference that arbitrary exception text containing HTTP 401 proves an absent side effect was also removed; it still classifies the error as authentication-related, but does not override uncertainty. Older snapshots without the new field remain compatible with the existing guard.

Successful actions retain existing completion receipts; a collected partial output retains its partial outcome; unknown or partially completed mutating operations are not blindly retried. This is not an exactly-once guarantee, and the structured outcome is only as reliable as the trusted adapter producing it. No claims are made that every failed download is safe.

Deterministic tests include a simulated 404 against an existing destination (unchanged), typed marker propagation, a corrected source path, preservation of an earlier completed result, a physically written partial file followed by an exception, blocked ambiguous and HTTP-401-text mutations, bounded replanning and outcome persistence after snapshot restore. Existing authorization and traversal tests pass. The direct test models the broker's response and file effects without a paid model call; it does not establish live reliability.

After the final source change, the full offline suite passed: **310 tests, one skipped**. The focused recovery, autonomous-workplace and capability suites passed 34 tests. The 262 frozen source hashes were rechecked after the live retest with no mismatches.

## Frozen live retest

The [v2 source and image manifest](../../benchmarks/manifests/workplace_recovery_retest_20261205_v2.json) pins the one procedural task, exact source hashes, original image, model and resource limits. An initial setup was interrupted before any agent inference after the adjacent 401-classification issue was discovered; its logs and earlier [manifest](../../benchmarks/manifests/workplace_recovery_retest_20261205.json) remain under the ignored result directory. The second setup ran one task, using the official evaluator unchanged. The earlier 0/6 and all twelve batch runs remain unchanged.

| Condition | Official score | Runtime state | Calls | Input / cached / output tokens | Reasoning tokens | Agent elapsed | Estimated agent cost |
|---|---:|---|---:|---:|---:|---:|---:|
| Previous frozen procedural | 0/6 | blocked | 8 | 34,193 / 0 / 2,806 | 469 | 47.64 s | $0.11353 |
| Corrected procedural retest | 6/6 | completed | 7 | 35,447 / 2,875 / 2,842 | 545 | 48.67 s | $0.11041 |

Agent estimates use the same token-rate assumptions as the original workplace report and exclude unmeasured simulator and evaluator charges; they are not invoices. Setup and authentication were host interventions, as before. No model-selected direct binding reference was required to establish this result.

The new agent's first listing of the instruction's `Documents/Data-Analysis` failed. It listed the parent, found `Documents/Data Analysis`, downloaded the source, inspected it, and used one `modify_workbook` invocation. Its requested output exists. Independent source/output comparison confirms the input SHA-256 remained unchanged, the `data` sheet and all original formulas were preserved, all 24 `x` cells became zero, B24 is 2809, B92 is 0.988, merged ranges match and all original cell styles except the intentionally populated B92 match. This is a bounded openpyxl check, not a guarantee of every workbook feature. See `results/workplace_recovery_retest_20261205_v2/runs/ds-fix-table-values-and-missing-answers/P/independent_workbook_check.json` and the private sanitized inference and trajectory records.

**The retest did not exercise the new download-specific 404 outcome.** In this run the listing failed before the initial download step was executed, and the agent then downloaded from the corrected folder. Therefore the corrected behavior for a failed download followed by a changed download is deterministically verified, but not validated by this live trajectory. The different outcome and fewer calls cannot be causally attributed to the fix from these two stochastic executions.

## Artifact revision assessment

The current `modify_workbook` and PDF operations require distinct source and output paths and create the destination using exclusive `xb` mode. That protects existing files, but a multi-step draft cannot be revised at the same requested destination. The content-addressed artifact store writes immutable data separately and does not provide an authorized publication contract for replacing workspace files. A future narrowly scoped publication operation could validate destination ownership and authorization, create and fsync a temporary file in the destination directory, atomically replace an explicitly authorized existing destination, and preserve the previous artifact/version and evidence. It would need tests for races, symlinks, crash recovery, cross-filesystem behavior and failure after replacement. No replacement operation was implemented or tested in this stage.

Security: raw execution snapshots may include session credentials and remain in Git-ignored private results; redaction is best effort and snapshots are not encrypted. Source hashes and official outputs can be verified from the manifest and results; do not publish raw records without review.
