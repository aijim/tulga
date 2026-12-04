# Parameterized workplace execution

## Previously unused official task

The official `hr-collect-feedbacks` task was selected from TheAgentCompany commit `98b68ef82a47690c316f42fddb05baafaab56851`. It asks for feedback from three coworkers and a review message whose assessment depends on those replies. The frozen source and redacted records are under `results/workplace_skill_hr_v1/`; `source_manifest.sha256` identifies that implementation. No evaluator data was supplied to the agent.

The collection skill was **explicitly configured**, not selected by the model. The host translated the public instruction into a skill plan, authenticated, looked up four named users and opened their direct-message rooms. These were six host setup API calls (login, user lookup, four room operations). The host then started the scheduler, stopped the first process, restored it and invoked the official evaluator. It did not deliver or route the replies. This setup is material human/host involvement and is not autonomous task-plan generation.

| Measure | Result |
|---|---:|
| Official checkpoints | 5/5 |
| Collection skill invocations | 1 |
| Recipients / actual replies | 3 / 3 |
| Agent request actions / final notification | 3 / 1 |
| Reply interpretation model calls | 3 |
| Final semantic review model calls | 1 |
| Request-generation / lifecycle model calls | 0 / 0 |
| Agent input / output tokens | 793 / 332 |
| Reported reasoning tokens | 0 |
| Start / resumed process elapsed | 2.1 / 17.0 seconds |
| Skill inference budget | 12 initial, 8 remaining |

The first process saved three independently waiting frames; a second PID restored them. All three actual replies were generated after restoration, and their arrival order differed from their request order. The event manager correlated each to its owning frame. The collection skill deterministically aggregated the three interpreted values; a semantic interpretation then formed the review, and the `notify` skill sent it. There was no numerical calculation in this task. The independent check records two positive and one negative observation, confirms that the delivered message says the overall performance was average, and verifies the exact message ID and text in the workplace service. See `independent_check.json`. This is a bounded check of this task, not a general sentiment evaluation.

At an illustrative **$2 per million input / $10 per million output** assumption, agent inference would cost about $0.0049; this is not a provider billing statement and excludes NPC, evaluator, setup calls and any caching. At least ten externally executed setup and agent actions were recorded. The original frozen bridge did not count polling calls, so the complete external-call count is unavailable. Later working code records polls. No retry or failure occurred in the live run; timeout, budget exhaustion and reverse-order handling were tested with controlled backends.

## Comparison with frozen equipment run

| Measure | Equipment v8 | HR collection skill |
|---|---:|---:|
| Official score | 1/4 | 5/5 |
| Agent model calls | 47 | 4 |
| Input / output tokens | 238,452 / 11,338 | 793 / 332 |
| Collection requests | 4 | 3 |
| Planning | LLM task plan | Explicitly configured host plan |
| Agent result | Completed report | Delivered review |

The tasks, data, output requirements and planning arrangements differ. These numbers are **not a matched efficiency comparison** and do not establish a causal improvement. The equipment score is preserved; its $2,376 arithmetic agrees with the observed replies and catalog, while the evaluator uses incompatible fixed assumptions and a literal navigation-string check. See `EQUIPMENT_CHECKPOINT_ANALYSIS.md`. No task-specific equipment workflow was added and no new equipment benchmark was run.

## Implementation and limits

`WorkplaceEventAgent.submit_skill_plan` executes the existing parameterized collection skill through workplace `request_reply`, per-frame event subscriptions, persistent pending executions and the existing scheduler. It accepts only caller-authorized contact mappings. Static unauthorized recipients are rejected before sending; dynamically resolved recipients are checked before each send. The collection interprets each reply with an inference budget, validates types, and completes frames deterministically. Clarification attempts are bounded; tool failures and timeouts do not become successful answers. The generic semantic interpretation and notification steps were needed by the selected task; they are not equipment-specific.

Purpose-specific interpretation prompts contain the current requirement, expected type, reply and applicable task constraints rather than the complete action registry. The ordinary hybrid planner and its full authorized registry remain available. The calculation skill can sum numeric fields or weighted fields, and `minor_currency` requires integer prices and integer quantities; source binding IDs are retained in the resulting provenance. This exact arithmetic was exercised in deterministic tests, not in the HR live task. Matching external catalog items and pricing them remains a semantic and integration concern.

The skill plan is explicitly configured, the messaging and room setup remain host responsibilities, and its collection and regular hybrid plans are not yet composed by a single model-selected plan. Current code changes after the HR run, including weighted minor-unit calculation, collection source-binding provenance, task constraints, static-contact prevalidation, per-recipient question overrides and poll instrumentation, are **not** part of that run's frozen source. Raw snapshots retain sensitive service state and are access-restricted but unencrypted; see `SECURITY_REMEDIATION.md`.
