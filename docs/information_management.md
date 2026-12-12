# Information Management

Tulga separates persistent execution information from the temporary context presented to a model. Information management implements the storage, identity, scope and access semantics of that information. Information is the shared foundation of the four functional components, not an active component itself. The Controller owns the runtime instances and applies updates; there is no separate InformationManager service class. The package `information_manager/` groups the supporting mechanisms.

## Core terminology

| Term | Meaning |
|---|---|
| Value | Immutable stored payload with type, identity and metadata. |
| Binding | Local name associated with a stored value identity. |
| Reference | Expression selecting a local binding or a path within it. |
| InformationView | Authorized view of a frame's local information. |
| Provenance | Evidence of origin and dependencies. |
| Coverage | Optional completeness evidence relative to a source or query scope. |

Information also includes WorkFrames and execution evidence. It is not a single global namespace.

## Values and bindings

Consider this illustrative state (not a serialized API format):

```text
DataStore
  value:1 = ["Alice", "Bob"]
  value:2 = ["Carol"]

Frame A                  Frame B
  attendees -> value:1    attendees -> value:2
```

The same local name can refer to different values in different frames. Rebinding does not mutate an existing stored value. Equal payloads need not share identity because their provenance may differ. Explicit whole-binding transfer can reuse an identity; universal zero-copy storage is not promised.

This value model also applies to hybrid Python: updating a list through a named
binding replaces that binding only. An alias, or another value containing the old
list, does not change. See the [copy-on-write example](executor.md#binding-local-changes)
before relying on ordinary Python mutation behavior.

## References and scope

References resolve against authorized local bindings, not arbitrary ancestor or sibling data.

```text
$attendees
$contacts[0].email
$search_result.parsed_output
$$name
```

The final expression represents a literal dollar-prefixed string. Resolution traverses validated paths; it does not evaluate Python or interpolate arbitrary strings. Unknown bindings and invalid paths are rejected.

A parent passes selected inputs into a child. The child publishes declared outputs when execution returns. Child-local temporary bindings do not automatically become parent bindings.

At the tool boundary, `$contacts[0].email` selects the actual stored field, not
the metadata descriptor shown in context. There is no implicit `.value` layer.
An application's own `value`, `result` or `parsed_output` field remains an ordinary
payload field and must be selected explicitly where appropriate; Tulga does not
automatically unwrap application dictionaries.

Application adapters may define a serialized payload format and resolve its
references before encoding it. That behavior belongs to the adapter; generic
arguments and execution summaries do not interpret a string based on a field name.
For example, a generic operation can safely store the literal string
`{"field":"$not_a_reference_here"}` without resolving its contents. A whole-value
argument such as `$record.field` still uses the usual authorized reference rules.

Pass references through a Plan's explicit inputs, then use ordinary local variable
names in its script. For example, an input `{"contacts": "$contacts"}` makes the
local name `contacts` available to the child. `$contacts` is reference syntax at
the input boundary, not Python syntax inside the script. References never grant
access to an unpassed parent or sibling binding.

## Provenance and coverage

Suppose a search returns 20 records from a paginated source. Provenance can identify the producing operation; coverage can indicate whether the result is complete for that query. A partial result must not be treated as the entire collection merely because its payload is a valid list.

Coverage distinguishes complete, partial, unknown and not-applicable evidence. Compound values may carry path annotations. Projection and derivation preserve supported evidence and use conservative fallback where completeness cannot be established. Coverage is not a proof of factual correctness.

Complete and partial claims identify a source or query scope. Whole-value
provenance records the dependencies of a value; path annotations describe evidence
for particular parts of it. Projection preserves those distinctions instead of
copying every global dependency into every child path. Distinct source identities,
versions and scopes remain distinct. Unsupported derivations retain dependency
evidence with unknown coverage rather than silently claiming completeness.

Persistent values are subject to recursive collection limits: by default, every
list and dictionary may contain at most 1,000 entries, including nested collections.
Native temporary computation has separate resource limits. See
[Executor limits](executor.md#limits-and-publication).

## Relationship to other components

The Controller owns and updates persistent information. The Context Constructor reads authorized information to build model input. Response Grounding resolves references and prepares transfers. The Executor consumes concrete inputs and returns outputs and metadata through transitions. None of these latter components independently updates the Controller's persistent state.

Context compression does not delete stored values. Conversely, a stored value is not necessarily visible or addressable by a particular model invocation.

## Implementation map

- `tulga/core/information_manager/store.py`: DataStore and stored identities.
- `view.py`: authorized access and transfer.
- `references.py`, `paths.py`: reference syntax and path resolution.
- `coverage.py`: coverage validation and derivation.
- `tulga/contracts/values.py`: immutable value representations.

See [Controller](controller.md), [Context Constructor](context_constructor.md) and [Response Grounding](response_grounding.md).
