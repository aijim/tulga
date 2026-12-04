# Acquisition-reuse audit

Before implementing reuse, `experiments.audit_acquisition_reuse` scanned frozen W2+ workplace, state-context workplace and A1 broad-retail traces. It examines captured delegated executions, not every internal or simulator call. A candidate read is selected conservatively by action name, with service requests limited to GET, HEAD and PROPFIND. Exact argument fingerprints are calculated independently within each run; credentials and arguments are not published. `results/acquisition_audit/summary.json` contains per-run aggregates.

| Data set | Runs | Successful candidate reads | Same request repeated | Identical captured result | Different captured result | Repeated across frames |
|---|---:|---:|---:|---:|---:|---:|
| W2+ workplace | 5 | 41 | 2 | 0 | 2 | 0 |
| State-context workplace | 5 | 40 | 0 | 0 | 0 | 0 |
| A1 broad retail | 20 | 107 | 1 | 0 | 1 | 0 |

The repeated actions were a workplace service read, a browser read and a retail order read. Each repeated decision consumed at least one model action-planning decision in its run. Differing captured results can reflect changing data, headers, timestamps or formatting; they do not independently prove a change to the underlying business object. A browser's current page and a mutable service or order cannot safely be assumed fresh merely from matching arguments. The audit does not establish that these reads were unnecessary, nor does it compare isolated benchmark environments against each other. These results do not justify enabling automatic caching on existing benchmark actions.

Content-addressed artifacts already deduplicate exact stored JSON values within an artifact store. The above result hashes describe captured action content, not a measurement of global artifact storage or semantic equivalence. The traces lack reliable shared tenant, account and permission identities and source-version evidence, so they cannot establish safe cross-task cache hits. The resolver is therefore opt-in and requires explicit registered action semantics and caller-supplied authorization boundaries. Benchmark drivers that do not supply these contracts continue to execute existing actions normally.

An additional snapshot check found seven artifact-backed binding references across W2+ and nine across the state-context runs. Counting separately per task, each set had one repeated content-addressed reference (six and eight distinct references respectively). This is a count of binding references, not repeated external acquisitions; content deduplication is already performed by the artifact store.
