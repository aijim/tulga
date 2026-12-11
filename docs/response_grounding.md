# Response Grounding

Response Grounding converts model output into structured, authorized decisions that the runtime can execute. A model proposal is not itself an execution command. Grounding establishes the structural and reference-level conditions for execution, not semantic correctness.

## From response to decision

```text
External model response
          |
   Parse and normalize
          |
   Typed decision + validation
          |
   Resolve references / prepare child
          |
   GoalSolver and Controller
```

The implementation supports JSON responses, native function calling and trusted typed decisions. Native normalization accepts at most one function call per response; it does not silently schedule multiple calls in parallel.

## Example: calling an operation

A model might propose the following JSON response, assuming a matching operation is registered and the binding is visible:

```json
{
  "kind": "tool",
  "name": "sum_expenses",
  "arguments": {"amounts": "$expenses"}
}
```

Here `sum_expenses` is an illustrative capability, not a claim that this operation ships with Tulga. If `expenses` resolves to `[12, 8]`, the prepared Call receives concrete values and applicable transfer metadata. The model does not need to reproduce the list.

The normalized decision is an `ExecuteProgram` containing a Call. A response such as `{"kind":"respond","text":"Done"}` becomes a `FinishGoal` decision subject to output and completion contracts.

## Validation and preparation

Grounding checks decision structure, registered operation membership, output contracts and reference admissibility. Child preparation merges explicit inputs, resolves authorized references and preserves applicable identity and metadata. Backend-specific lowering hooks may prepare admitted programs. Concrete operation argument types are also checked by the Executor.

Unknown references, invalid paths and incompatible decisions produce preparation errors. Feedback can be included in subsequent context. Parser tolerance does not bypass authorization.

Independent invalid reference leaves can be reported together, with argument
locations to show what needs correcting. A malformed structure or unresolved value
can prevent dependent checks; admission does not guess the missing value or execute
the program to validate it. Whether a rejected proposal can be corrected on the
next decision or terminates the Goal depends on the error and preparation boundary.

Plan preparation uses the configured interpreter's supported syntax and limits.
Enabling hybrid computation does not authorize arbitrary Python. A Plan still has
one `result`; named output fields are rejected before its operations execute.
Reference resolution preserves actual value types, so later operation validation
checks the resolved data rather than only the reference string.

## Completion is not correctness

If a Goal requires a successful `submit_report` operation, final text saying that the report was submitted is insufficient. Completion checks use actual successful-operation facts from the Controller. Even a successful operation cannot prove that the report contains the right figures.

## Boundaries

Grounding does not dispatch external tools, modify persistent information, or change frame lifecycle. GoalSolver coordinates preparation and the Controller applies transitions. Information-management utilities supply reference and transfer semantics over Controller-authorized information.

## Implementation map

- `tulga/core/response_grounding/parser.py`: normalization.
- `grounding.py`: typed decisions and grounding interface.
- `validator.py`: decision and completion checks.
- `preparation.py`: reference resolution, transfer and lowering.
- `tulga/contracts/decisions.py`: ExecuteProgram and FinishGoal.

See [Context Constructor](context_constructor.md), [Information Management](information_management.md) and [Executor](executor.md).
