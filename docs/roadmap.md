# Roadmap

Priorities should follow concrete application requirements and controlled evidence rather than adding orchestration mechanisms for their own sake.

1. Keep the public facade, deterministic tests, authorization boundaries and project-reporting example maintainable.
2. Validate information access and context sufficiency on suitable real tasks, including exact references and genuinely large outputs; account for retrieval and incomplete work.
3. Improve service integrations and recovery only for observed failures, preserving event correlation and side-effect reconciliation.
4. Evaluate durable infrastructure such as Temporal separately, and adopt it only if it replaces responsibilities with demonstrable benefits.

Automatic strategy selection, procedural learning, full OCHS belief integration and additional orchestration frameworks are research proposals, not v0.1 commitments. See the [research summary](../research/RESEARCH_SUMMARY.md) and [framework assessment](../research/framework-integration/FRAMEWORK_MIGRATION_ASSESSMENT.md).

## Future design task: cache-aware context construction

Investigate whether stable prompt prefixes and intentional ordering can improve provider cache reuse while preserving complete, correctly ordered task instructions, evidence, authorization boundaries and information access. Evaluate recorded cache-read and cache-write usage alongside task correctness, latency and total cost; do not assume that a smaller prompt or a cache hit improves accuracy or reduces cost. This is a candidate for separate design and review, not a change to the frozen benchmark runtime.
