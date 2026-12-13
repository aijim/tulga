import json
import time

import pytest

from tulga import GoalFailed, build_context, context, goal

from test_invocation import cell, done, script


def test_context_observes_cells_mutations_and_current_names():
    @goal
    def f(values: list[int]) -> list[int]:
        """Update the list."""

    seen = []

    def model(prompt):
        seen.append(prompt)
        return [
            cell(
                "name = 2; transient = 1; values.append(9); print('observation', name)"
            ),
            cell("name = 7; del transient"),
            done("values"),
        ][len(seen) - 1]

    with context(model=model):
        values = [3]
        assert f(values) is values
    assert seen[1]["variables"]["name"] == 2
    assert seen[1]["variables"]["transient"] == 1
    assert seen[1]["variables"]["values"]["preview"] == [3, 9]
    assert seen[1]["history"][-1]["output"] == "observation 2\n"
    assert seen[2]["variables"]["name"] == 7
    assert "transient" not in seen[2]["variables"]


def test_context_does_not_call_arbitrary_repr_or_object_methods():
    class Host:
        def __repr__(self):
            raise AssertionError("repr must never be called")

        def __str__(self):
            raise AssertionError("str must never be called")

        def __len__(self):
            raise AssertionError("len must never be called")

        @property
        def __signature__(self):
            raise AssertionError("instance signature property must not run")

    host = Host()

    def lookup(identifier: int, endpoint=host) -> int:
        """Find the value by ID."""
        return identifier

    @goal(namespace={"lookup": lookup})
    def f(item: object = host) -> object:
        """Return the object."""

    def model(prompt):
        assert prompt["variables"]["item"] == {"type": "Host"}
        description = prompt["variables"]["lookup"]
        assert description["description"] == "Find the value by ID."
        assert "identifier: int" in description["signature"]
        assert "<Host>" in description["signature"]
        return done("item")

    with context(model=model):
        assert f() is host


def test_bounded_context_keeps_objective_contract_and_current_state():
    @goal(
        namespace={"collection": list(range(20000)), "large": {"a" * 10000: "z" * 5000}}
    )
    def f(flag: bool) -> bool:
        """Return the flag unchanged."""

    seen = []

    def model(prompt):
        seen.append(prompt)
        assert (
            len(
                json.dumps(
                    prompt, ensure_ascii=True, allow_nan=False, separators=(",", ":")
                )
            )
            <= 1100
        )
        assert prompt["return_annotation"] == "bool"
        assert prompt["instructions"] == "Use the actual collection."
        return (
            cell("globals().update({f'var_{n}': n for n in range(70)})")
            if len(seen) == 1
            else done("flag")
        )

    with context(
        model=model, max_context_bytes=1100, instructions="Use the actual collection."
    ):
        assert f(True)
    summary = seen[0]["variables"]["collection"]
    assert summary["length"] == 20000
    assert summary["preview"] == [0, 1, 2, 3] and summary["omitted"] == 19996
    assert seen[1]["omitted"]["variables"] > 0
    assert "flag" in seen[1]["variables"]
    assert any(key.startswith("var_") for key in seen[1]["variables"])
    with context(model=script(), max_context_bytes=4):
        with pytest.raises(GoalFailed, match="context limit"):
            f(True)


def test_custom_builder_and_summarizer_get_bounded_views():
    class Blob:
        def __init__(self, size):
            self.size = size

    blob = Blob(30)

    @goal(namespace={"blob": blob})
    def f(value: int) -> int:
        """Return a number."""

    def summary(obj):
        return {"selected_size": obj.size} if isinstance(obj, Blob) else None

    def builder(*, function, namespace, history, settings):
        assert function.__name__ == "f"
        assert namespace["blob"] is blob
        with pytest.raises(TypeError):
            namespace["new"] = 0
        payload = build_context(
            function=function, namespace=namespace, history=history, settings=settings
        )
        payload.update(
            objective="Attempt to override core fields",
            marker="local notes",
            dropped="w" * 9000,
        )
        return payload

    def model(prompt):
        assert prompt["objective"] == "Return a number."
        assert prompt["variables"]["blob"] == {"selected_size": 30}
        assert prompt["marker"] == "local notes"
        assert "dropped" not in prompt and prompt["omitted"]["fields"] == 1
        return cell("marker = True") if not prompt["history"] else done("value")

    with context(
        model=model, context_builder=builder, summarize=summary, max_context_bytes=1000
    ):
        assert f(14) == 14


@pytest.mark.parametrize(
    "bad",
    [
        {"kind": "execute", "code": "", "extra": 1},
        '{"kind":"execute","kind":"fail","reason":"spoof"}',
        {"kind": []},
        {"kind": "return", "name": "a.b"},
        "not JSON",
        {"kind": "return", "name": "class"},
        cell("answer = " + chr(0)),
        cell("answer = " + chr(0xD800)),
    ],
)
def test_malformed_action_is_rejected_with_feedback(bad):
    @goal
    def f(value: int) -> int:
        """Return a number."""

    def model(prompt):
        if not prompt["history"]:
            return bad
        assert prompt["history"][-1]["status"] == "rejected_action"
        return done("value")

    with context(model=model):
        assert f(6) == 6


def test_syntax_runtime_and_return_validation_correction_preserve_effects():
    @goal
    def f(value: list[int]) -> int:
        """Modify once and return a number."""

    checks = [
        (None, cell("invalid =")),
        ("cell_error", cell("value.append(3); {}['missing']")),
        ("cell_error", done("value")),
        ("rejected_return", done("unknown")),
        ("rejected_return", cell("answer = sum(value)")),
        ("executed", done("answer")),
    ]
    position = iter(checks)

    def model(prompt):
        status, response = next(position)
        if status:
            assert prompt["history"][-1]["status"] == status
        return response

    value = [1]
    with context(model=model):
        assert f(value) == 4
        assert value == [1, 3]


def test_undetermined_external_effects_propagate_without_repeat():
    writes = []
    failure = OSError("connection lost after write")

    def write():
        writes.append("written")
        raise failure

    @goal(namespace={"write": write})
    def f() -> None:
        """Perform a write."""

    with context(model=script(cell("write()"))):
        with pytest.raises(OSError) as error:
            f()
    assert error.value is failure and writes == ["written"]


def test_provider_failure_of_nested_goal_propagates_even_if_correctable_type():
    error = ValueError("provider")

    @goal
    def nested() -> int:
        """Nested."""

    @goal(namespace={"nested": nested})
    def f() -> int:
        """Call the nested Goal."""

    def model(prompt):
        if prompt["objective"] == "Nested.":
            raise error
        return cell("answer = nested()")

    with context(model=model), pytest.raises(ValueError) as caught:
        f()
    assert caught.value is error


def test_sync_timeout_at_checkpoint_and_executor_hook():
    seen = []

    def executor(code, namespace):
        seen.append(code)
        exec(code, namespace, namespace)

    @goal
    def f(value: int) -> int:
        """Use a custom executor."""

    with context(
        model=script(cell("answer = value * 3"), done("answer")), executor=executor
    ):
        assert f(4) == 12
    assert seen == ["answer = value * 3"]

    def slow_model(prompt):
        time.sleep(0.02)
        return done("value")

    with context(model=slow_model, timeout=0.001), pytest.raises(TimeoutError):
        f(7)


def test_trace_has_no_arguments_code_outputs_or_failure_details():
    events = []

    @goal
    def f(value: str) -> str:
        """Return the value."""

    with context(
        model=script(cell("print('private')"), done("value")), trace=events.append
    ):
        assert f("top secret") == "top secret"
    names = [x["event"] for x in events]
    assert names == [
        "invocation_started",
        "model_requested",
        "action_received",
        "cell_started",
        "cell_completed",
        "model_requested",
        "action_received",
        "invocation_returned",
    ]
    assert len({x["invocation_id"] for x in events}) == 1
    assert all(
        "private" not in json.dumps(x) and "secret" not in json.dumps(x) for x in events
    )


def test_sync_timeout_expiring_during_context_build_skips_model_request():
    @goal
    def f(value: int) -> int:
        """Return the value."""

    def builder(**kwargs):
        time.sleep(0.02)
        return build_context(**kwargs)

    with context(model=script(), context_builder=builder, timeout=0.001):
        with pytest.raises(TimeoutError):
            f(3)


def test_process_exit_is_a_native_exception():
    @goal
    def f() -> None:
        """Exit."""

    with context(model=script(cell("raise SystemExit(7)"))):
        with pytest.raises(SystemExit) as error:
            f()
    assert error.value.code == 7
