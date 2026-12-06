# Autonomous attendance after derived-rule contract correction

The user requested completion of the attendance task after the derived-rule contract fix. Runtime changes were frozen as the base `895d0a1` plus the two source files and hashes in the [manifest](../../benchmarks/manifests/attendance_derived_fix_autonomous_20261206.json); the benchmark image and simulator remained unchanged. One reactive agent and the official evaluator were used. Original task instructions were supplied; the configured oracle procedure was not provided to the model. Raw traces, source snapshots, benchmark data and artifacts remain in ignored private result directories.

## Results

| Attempt | Agent calls | Runtime | Official score | Output |
| --- | ---: | --- | ---: | --- |
| First, 18-call limit | 18 | Blocked when call budget exhausted | 1/4 on incomplete execution | No requested workbook |
| Fresh run, 30-call limit | 21 | Completed | 1/4 | Requested workbook created |

The first run passed the previously failing derived operations: six `process_table` actions returned completed, with no recorded action errors. It had not generated the final workbook when the 18-call limit ended. The second run was a separate fresh execution with the same source and task but a higher call limit, not a restored continuation or a matched one-shot comparison. It completed with one recovered `TypeError: expected dict` in its history. The official score is retained independently of the output checks and is not evidence that the evaluator verified the full deliverable. This is one successful model-driven execution after a failed-to-complete attempt, not a reliability estimate or proof that the description change alone caused success.

## Independent artifact checks

The requested `/workspace/department-april-attendace.xlsx` was captured from the benchmark container and copied to the ignored result directory as `department-april-attendace.xlsx`. Openpyxl checks found one worksheet, the four requested column names, six department rows, and **18/18 numeric metrics matching** the independently calculated historical reference. The exact CSV content in the recorded observations matches the source used for that reference. The expected names and department associations appear together in the three recorded replies; this is a bounded text check, not an exhaustive semantic or identity audit. The independently calculated reference uses the task's inclusive 17:30–18:00 departure boundaries. The checks do not establish preservation of every workbook feature or prove source-file preservation after the benchmark container was removed.

The official evaluator reported 1/4 despite the independently checked workbook. Its saved output gives only four checkpoint booleans, without enough detail here to explain every discrepancy; do not replace its score with the independent result. The captured artifact is a local copy of the benchmark-container output, not evidence of delivery to an external service.

## Usage and limits

The 18-call attempt recorded 354,089 input / 1,276 output agent tokens and three simulator calls (2,333 input / 169 output). The completed 21-call attempt recorded 463,477 input / 1,690 output agent tokens, of which 2,451 input tokens were cached, 460,963 were reported cache-write tokens and 103 output tokens were reasoning tokens. Its three simulator calls used 2,320 input / 146 output tokens. Under the earlier standard-rate assumptions, estimated costs were approximately $0.899 for the first attempt and $1.171 for the completed attempt, including recorded simulator usage; these are not invoices and unknown charges remain unknown. Conservative reservations stayed within the existing $20 diagnostic ceiling, including previously recorded runs and their allowance. No broad benchmark was launched.

The focused frozen-candidate contract and budget tests passed four tests with Python sockets blocked. An initial invocation from the repository working directory incorrectly imported the original experimental recorder and produced three guard-test failures; rerunning from `/tmp` with the candidate source on `PYTHONPATH` passed. This was a test-environment issue, not a model failure. The previous contract-failure replay and Stage 6 results are preserved.
