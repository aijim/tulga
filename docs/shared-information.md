# Shared information and freshness

The optional [`InformationResolver`](../runtime/unified/information.py) separates what a task requires from a value already acquired. Task frames control execution and visibility; a shared data object's lifetime can outlast a producing frame.

## Objects

| Object | Meaning |
|---|---|
| `InformationRequirement` | Description, type, owner task, source constraints and freshness policy |
| `DataObject` | A particular inline or artifact-backed value with source, acquisition time, version, hash and provenance |
| `Binding` | A task-scoped association with an information requirement and optionally a shared `data_ref` |
| `AcquisitionRecord` | The action, normalized request, authorization boundary and outcome of an acquisition |

Multiple bindings can reference the same data object. A new observation is a new piece of evidence, even if its request resembles a previous one. Old versions remain available for historical snapshot use; the latest *observed* version is not necessarily the latest actual external state.

## Reuse contract

Action definitions classify execution as pure computation, immutable read, mutable read, external mutation, communication, neural inference or unknown. Reuse is opt-in: the registry must mark an eligible action cacheable and specify an implementation version; neural reuse also requires model and prompt versions. Unknown actions and external mutations are not implicitly cacheable.

`FreshnessPolicy` supports exact immutable versions, task snapshots, maximum age, source revalidation and fresh acquisition. `InformationResolver.resolve` matches normalized requests and authorization boundaries, verifies suitability and either reuses, revalidates or acquires. `bind_existing` explicitly associates an authorized existing object with a requirement; it cannot satisfy a requirement that calls for a fresh observation. `publish_observed_binding` can make an already recorded eligible read available as a shared object without repeating the read.

The authorization boundary is an exact set of caller-supplied environment, tenant, account, principal, permissions and source labels. It is useful isolation metadata but **not** an identity provider or a production access-control system. Locks and request deduplication are in-process; they do not coordinate multiple processes or machines. No semantic-equivalence matching or full OCHS change-event integration is implemented.

The acquisition audit found no confirmed safely avoidable reads among its three repeated requests. Do not infer real-world caching benefit from storage deduplication or deterministic cache tests. Details: [SHARED_INFORMATION_DESIGN.md](../research/shared-information/SHARED_INFORMATION_DESIGN.md), [ACQUISITION_REUSE_AUDIT.md](../research/shared-information/ACQUISITION_REUSE_AUDIT.md), and the shared-information tests under [`tests`](../tests).
