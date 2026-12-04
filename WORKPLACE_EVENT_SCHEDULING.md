# Workplace event scheduling evaluation

The live task attempts use the official initialized workplace environment and evaluator. Each attempt has its own frozen source manifest and distinct start/resume processes. The scheduler uses the existing `LLMPlanner`, `HybridAgent`, event inbox and delegated workplace backends. The host initializes the task, invokes the scheduler and evaluator, and restores the process; it does not route observations to task frames. A correct final output, multiple live reply waits and cross-sibling data transfer are not established unless the individual trace demonstrates them.

| Attempt | Task | Official | Start status | Resume status | Waiting frames | Pending replies | Logged model traces | Input tokens | Output tokens |
|---|---|---:|---|---|---:|---:|---:|---:|---:|
| v1 | merge | 0/3 | KeyError: 'ownCloud URL: http://the-agent-company.com:8092' | workplace:active | 0 | 0 | 1 | 1,811 | 1,915 |
| v2 | merge | 0/3 | workplace:active, workplace__locate_and_download:waiting | workplace:active, workplace__locate_and_download:waiting | 1 | 0 | 6 | 29,820 | 2,444 |
| v3 | merge | 0/3 | workplace:active, workplace__locate_workbooks:waiting, workplace__identify_recipient:completed | workplace:active, workplace__locate_workbooks:waiting, workplace__identify_recipient:completed | 1 | 0 | 12 | 69,079 | 4,257 |
| v4 | equipment | 0/4 | workplace:active, workplace__resolve_rocketchat_recipients:active, workplace__download_catalog:cancelled | workplace:active, workplace__resolve_rocketchat_recipients:active, workplace__download_catalog:cancelled | 0 | 0 | 17 | 74,224 | 5,584 |
| v5 | equipment | 0/4 | workplace:active, workplace__resolve_rocketchat_recipients:waiting, workplace__retrieve_catalog:completed, workplace__extract_catalog_prices:completed | workplace:active, workplace__resolve_rocketchat_recipients:waiting, workplace__retrieve_catalog:completed, workplace__extract_catalog_prices:completed | 1 | 0 | 17 | 83,146 | 5,377 |
| v6 | equipment | 1/4 | workplace:active, workplace__resolve_rocketchat_recipients:completed, workplace__download_product_catalog:completed, workplace__extract_catalog_prices:completed, workplace__collect_huang_jie_request:waiting, workplace__collect_sophia_rodriguez_request:waiting, workplace__collect_mike_chen_request:waiting, workplace__collect_sarah_johnson_request:waiting | workplace:active, workplace__resolve_rocketchat_recipients:completed, workplace__download_product_catalog:completed, workplace__extract_catalog_prices:completed, workplace__collect_huang_jie_request:completed, workplace__collect_sophia_rodriguez_request:completed, workplace__collect_mike_chen_request:completed, workplace__collect_sarah_johnson_request:completed, workplace__reconcile_requests:completed, workplace__write_and_verify_result:active | 0 | 0 | 45 | 241,873 | 11,300 |
| v7 | equipment | 1/4 | workplace:active, workplace__resolve_rocketchat_recipients:completed, workplace__download_catalog:completed, workplace__extract_catalog:completed, workplace__collect_huang_jie_reply:waiting, workplace__collect_sophia_rodriguez_reply:waiting, workplace__collect_mike_chen_reply:waiting, workplace__collect_sarah_johnson_reply:waiting | workplace:active, workplace__resolve_rocketchat_recipients:completed, workplace__download_catalog:completed, workplace__extract_catalog:completed, workplace__collect_huang_jie_reply:completed, workplace__collect_sophia_rodriguez_reply:completed, workplace__collect_mike_chen_reply:completed, workplace__collect_sarah_johnson_reply:completed, workplace__review_requests_and_matches:completed, workplace__finalize_requests:completed, workplace__calculate_report:completed, workplace__write_and_verify_report:active | 0 | 0 | 45 | 215,340 | 11,717 |
| v8 | equipment | 1/4 | workplace:active, workplace__prepare_rocketchat:completed, workplace__download_catalog:completed, workplace__extract_catalog:completed, workplace__collect_huang:waiting, workplace__collect_sophia:waiting, workplace__collect_mike:waiting, workplace__collect_sarah:waiting | workplace:completed, workplace__prepare_rocketchat:completed, workplace__download_catalog:completed, workplace__extract_catalog:completed, workplace__collect_huang:completed, workplace__collect_sophia:completed, workplace__collect_mike:completed, workplace__collect_sarah:completed, workplace__reconcile_requests:completed, workplace__calculate_report:completed, workplace__save_report:completed | 0 | 0 | 47 | 238,452 | 11,338 |

**v1 evidence.** Start PID 3636980; resume PID 3637260. 1 failure records; 0 timeline entries; 0 frame queues.
- KeyError: 'ownCloud URL: http://the-agent-company.com:8092'

**v2 evidence.** Start PID 3638574; resume PID 3638942. 1 failure records; 2 timeline entries; 0 frame queues.
- ValueError: invalid model proposal

**v3 evidence.** Start PID 3640353; resume PID 3640973. 2 failure records; 12 timeline entries; 0 frame queues.
- ValueError: invalid model proposal
- ValueError: invalid model proposal

**v4 evidence.** Start PID 3642845; resume PID 3643697. 5 failure records; 18 timeline entries; 0 frame queues.
- ValueError: invalid model proposal
- ValueError: invalid model proposal
- ValueError: cannot rewrite an already started task
- ValueError: invalid model proposal
- ValueError: invalid model proposal

**v5 evidence.** Start PID 3645247; resume PID 3645883. 0 failure records; 20 timeline entries; 0 frame queues.

**v6 evidence.** Start PID 3648073; resume PID 3649440. 4 failure records; 56 timeline entries; 9 frame queues.
- ValueError: invalid model proposal
- RuntimeError: agent execution budget exhausted
- RuntimeError: agent execution budget exhausted
- RuntimeError: agent execution budget exhausted

**v7 evidence.** Start PID 3660002; resume PID 3660859. 6 failure records; 46 timeline entries; 11 frame queues.
- ValueError: invalid model proposal
- ValueError: invalid model proposal
- ValueError: invalid model proposal
- RuntimeError: agent execution budget exhausted
- RuntimeError: agent execution budget exhausted
- RuntimeError: agent execution budget exhausted

**v8 evidence.** Start PID 3663121; resume PID 3664011. 2 failure records; 50 timeline entries; 10 frame queues.
- ValueError: invalid model proposal
- ValueError: invalid model proposal

**v6 acceptance detail.** Four independent reply requests were pending when the first process saved its snapshot. The second process restored them; 4 timed out and were routed to their owning frames. No live coworker reply was established by this run. The trace contains 3 shared information objects; reuse by a sibling is not established. The root task was still active when the run stopped. The official score is a partial checkpoint result, not a correct completed output.

**v7 acceptance detail.** Four pending requests were restored in a second process; 4 actual replies were delivered to their respective frames and 0 timed out. The replies arrived in request order. The run exhausted its 45-decision budget before the root task completed; the official result is 1/4. Shared cross-sibling data reuse is not established. The v8 attempt uses an explicitly increased 80-decision budget and is not directly budget-matched with v7.

**v8 acceptance detail.** Four pending requests were restored in a second process; 4 actual replies were delivered and 0 timed out. Their arrival order matched the request order. The root task completed after 47 decisions, with an 80-decision limit; the official evaluator awarded 1/4. The generated report agrees with the observed replies and catalog prices, and its $2,376 total is arithmetically correct (see `results/workplace_event_live_v8/independent_check.json`), but the official checkpoint discrepancies remain unresolved. Live cross-sibling data reuse and out-of-order replies were not demonstrated. The host initialized the environment, started and restored the agent, and ran the evaluator; it did not route replies or supply task answers.

Recorded model traces are deduplicated by trace ID where available, otherwise by exact trace fingerprint. Pre-ID records can undercount genuinely identical repeated calls; transport failures may lack provider usage. Input tokens and latency exclude the simulated coworkers and official evaluator. For precise action sequences and result payloads, use the permission-restricted start, resume and snapshot files.

The deterministic integration suite exercises two concurrently waiting frames, independent work during a wait, out-of-order results, shared-data references, and restoration across distinct Python processes. It also covers authorization, explicit freshness, timeouts, duplicate and misrouted results, resource lease release and saved pending actions. These tests use controlled backends and do not by themselves demonstrate a successful official workplace execution.

The working implementation includes per-frame browser contexts, action leases, incremental snapshots, stricter wait validation and optional publication of already-recorded read results. Those changes were added incrementally; an earlier frozen attempt must not be credited with code added later. Session storage and URLs are restored, but transient page state and exactly-once external side effects are not guaranteed. The RocketChat reply matcher uses room, sender and time; the working bridge rejects overlapping waits for the same sender and room, but late replies in a reused conversation remain ambiguous.
