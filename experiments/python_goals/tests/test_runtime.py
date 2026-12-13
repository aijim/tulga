from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any, Callable
import gc
import inspect
import weakref

import pytest

from python_goals import Execute, Fail, Finish, GoalBudgetExceeded, GoalFailed, GoalRuntime, goal


class ScriptedModel:
    def __init__(self, *actions):
        self.actions = iter(actions)
        self.contexts = []

    def next_action(self, context):
        self.contexts.append(context)
        return next(self.actions)


def test_native_argument_binding_and_defaults():
    @goal
    def choose(item: int, /, extra: int = 3, *, factor: int = 2) -> int:
        """Calculate an amount."""

    model = ScriptedModel(Execute("answer = (item + extra) * factor"), Finish("answer"))
    with GoalRuntime(model).task():
        assert choose(4, factor=5) == 35
        with pytest.raises(TypeError, match="positional only"):
            choose(item=4)
        with pytest.raises(TypeError, match="argument 'item'"):
            choose("4")
    assert list(inspect.signature(choose).parameters) == ["item", "extra", "factor"]
    assert model.contexts[0].input_names == ("item", "extra", "factor")
    assert model.contexts[0].bindings == {"item": "4", "extra": "3", "factor": "5"}
    assert model.contexts[0].objective == "Calculate an amount."


def test_annotated_variadic_arguments():
    @goal
    def count(*items: int, **named: int) -> int:
        """Sum the numbers."""

    model = ScriptedModel(Execute("total = sum(items) + sum(named.values())"), Finish("total"))
    with GoalRuntime(model).task():
        assert count(1, 2, extra=3) == 6
        with pytest.raises(TypeError, match="argument 'items'"):
            count(1, "wrong")
        with pytest.raises(TypeError, match="argument 'named'"):
            count(1, extra="wrong")


def test_cells_share_globals_and_functions():
    @goal
    def count() -> int:
        """Return the computed count."""

    model = ScriptedModel(
        Execute("items = [1]\ndef size():\n    return len(items)"),
        Execute("items.append(2)\nanswer = size()"),
        Finish("answer"),
    )
    with GoalRuntime(model).task():
        assert count() == 2
    assert len({c.frame_id for c in model.contexts}) == 1
    assert model.contexts[1].bindings["items"] == "list with 1 items"
    assert model.contexts[2].bindings["items"] == "list with 2 items"
    assert model.contexts[2].history[1].endswith("answer = size()")


def test_goals_compose_with_native_functions_and_nested_goals():
    def double(value: int) -> int:
        """Double one number."""
        return value * 2

    @goal(capabilities=[double])
    def child(value: int) -> int:
        """Choose a child result."""

    @goal(capabilities=[child])
    def parent(value: int) -> int:
        """Combine an input and a child result."""

    def ordinary(value):
        return parent(value) + 1

    model = ScriptedModel(
        Execute("local = value + 1\nchild_result = child(value)"),
        Execute("assert 'local' not in globals()\nlocal = double(value)"),
        Finish("local"),
        Execute("answer = local + child_result"),
        Finish("answer"),
    )
    with GoalRuntime(model).task():
        assert ordinary(3) == 11
    outer, inner, _, resumed, _ = model.contexts
    assert inner.parent_id == resumed.frame_id == outer.frame_id
    assert inner.frame_id != outer.frame_id
    assert outer.parent_id is None
    assert inner.capabilities[0].description == "Double one number."
    assert inner.capabilities[0].signature == "(value: int) -> int"
    assert resumed.bindings["local"] == "4"


def test_independent_invocations_and_caller_names_are_not_inherited():
    @goal
    def choose() -> int:
        """Return a value."""

    def call():
        caller_only = 12
        return choose() + caller_only

    model = ScriptedModel(
        Execute("local = 1\nassert 'caller_only' not in globals()"),
        Finish("local"),
        Execute("assert 'local' not in globals()\nlocal = 2"),
        Finish("local"),
    )
    with GoalRuntime(model).task():
        assert call() == 13
        assert call() == 14
    first, _, second, _ = model.contexts
    assert first.frame_id != second.frame_id
    assert first.parent_id is second.parent_id is None
    assert second.bindings == {}


def test_mutable_inputs_and_outputs_keep_their_python_identity():
    @goal
    def edit(values: list[int]) -> list[int]:
        """Edit the list in place."""

    items = [1]
    model = ScriptedModel(Execute("values.append(2)"), Finish("values"))
    with GoalRuntime(model).task():
        assert edit(items) is items
    assert items == [1, 2]


def test_returned_function_still_owns_its_globals():
    @goal
    def make_reader() -> Callable[[], int]:
        """Build a callable."""

    model = ScriptedModel(
        Execute("value = 8\ndef reader() -> int:\n    return value"),
        Finish("reader"),
    )
    with GoalRuntime(model).task():
        reader = make_reader()
    assert reader() == 8


def test_return_contract_checks_every_collection_item():
    @goal
    def choose() -> list[int]:
        """Return integers."""

    model = ScriptedModel(Execute("answer = [1, 'wrong']"), Finish("answer"))
    with GoalRuntime(model).task():
        with pytest.raises(TypeError, match="return value"):
            choose()


@pytest.mark.parametrize(
    ("action", "message"),
    [(Fail("unresolved"), "unresolved"), (Finish("absent"), "unknown result binding")],
)
def test_explicit_failure_and_invalid_return_binding(action, message):
    @goal
    def choose() -> int:
        """Find a value."""

    with GoalRuntime(ScriptedModel(action)).task():
        with pytest.raises(GoalFailed, match=message):
            choose()


def test_native_exception_propagates_to_caller():
    @goal
    def choose() -> int:
        """Find a value."""

    with GoalRuntime(ScriptedModel(Execute("raise LookupError('not found')"))).task():
        with pytest.raises(LookupError, match="not found"):
            choose()


def test_parent_can_catch_child_failure_and_continue():
    @goal
    def child() -> int:
        """Find a child value."""

    def recover() -> int:
        try:
            return child()
        except GoalFailed:
            return 7

    @goal(capabilities=[recover])
    def parent() -> int:
        """Find a parent value."""

    model = ScriptedModel(Execute("answer = recover()"), Fail("unresolved"), Finish("answer"))
    with GoalRuntime(model).task():
        assert parent() == 7
    assert model.contexts[1].parent_id == model.contexts[2].frame_id


@pytest.mark.parametrize("fail", [False, True])
def test_unreturned_bindings_are_released_after_completion(fail):
    refs = []

    class Marker:
        pass

    def allocate() -> Any:
        obj = Marker()
        refs.append(weakref.ref(obj))
        return obj

    @goal(capabilities=[allocate])
    def choose() -> int:
        """Use a temporary object."""

    action = Fail("unresolved") if fail else Finish("answer")
    model = ScriptedModel(Execute("temporary = allocate()\nanswer = 1"), action)
    with GoalRuntime(model).task():
        if fail:
            with pytest.raises(GoalFailed):
                choose()
        else:
            assert choose() == 1
        gc.collect()
        assert refs[0]() is None


def test_per_invocation_budget_counts_finish_as_a_decision():
    @goal(max_steps=1)
    def choose() -> int:
        """Return a value."""

    model = ScriptedModel(Execute("answer = 1"))
    with GoalRuntime(model).task():
        with pytest.raises(GoalBudgetExceeded) as error:
            choose()
    assert (error.value.scope, error.value.limit) == ("invocation", 1)


def test_nested_and_later_goals_share_task_budget():
    @goal
    def child(value: int) -> int:
        """Return the child input."""

    @goal(capabilities=[child])
    def parent(value: int) -> int:
        """Return a child result."""

    model = ScriptedModel(
        Execute("answer = child(value)"), Finish("value"), Finish("answer"), Finish("value")
    )
    runtime = GoalRuntime(model, max_task_steps=3)
    with runtime.task():
        assert parent(5) == 5
        with pytest.raises(GoalBudgetExceeded) as error:
            child(1)
        assert (error.value.scope, error.value.limit) == ("task", 3)
    with runtime.task():
        assert child(9) == 9


def test_nested_goal_cannot_exceed_shared_budget():
    @goal
    def child() -> int:
        """Find a value."""

    @goal(capabilities=[child])
    def parent() -> int:
        """Call the child."""

    model = ScriptedModel(Execute("answer = child()"))
    with GoalRuntime(model, max_task_steps=1).task():
        with pytest.raises(GoalBudgetExceeded) as error:
            parent()
    assert error.value.scope == "task"
    assert len(model.contexts) == 1


def test_concurrent_calls_do_not_mix_namespaces():
    barrier = Barrier(2, timeout=5)

    class ConcurrentModel:
        def next_action(self, context):
            barrier.wait()
            if not context.history:
                return Execute("local = value")
            return Finish("local")

    @goal
    def choose(value: int) -> int:
        """Return the input."""

    runtime = GoalRuntime(ConcurrentModel(), max_task_steps=2)

    def call(value):
        with runtime.task():
            return choose(value)

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(call, [17, 39])) == [17, 39]


def test_annotations_docstring_and_active_task_are_required():
    with pytest.raises(TypeError, match="must be annotated"):
        @goal
        def missing_contract(value) -> int:
            """Return the value."""

    with pytest.raises(TypeError, match="must be synchronous"):
        @goal
        async def asynchronous() -> int:
            """Return a value."""

    @goal
    def choose() -> int:
        """Choose a value."""

    with pytest.raises(RuntimeError, match="inside GoalRuntime.task"):
        choose()


def test_context_preview_is_bounded_and_avoids_user_repr():
    class NoRepr:
        def __repr__(self):
            raise AssertionError("user repr was called")

    @goal
    def choose(value: object, text: str, items: list[int]) -> object:
        """Return the object."""

    obj = NoRepr()
    model = ScriptedModel(Finish("value"))
    with GoalRuntime(model).task():
        assert choose(obj, "a" * 5_000, list(range(1_000))) is obj
    bindings = model.contexts[0].bindings
    assert bindings["value"] == "NoRepr"
    assert len(bindings["text"]) < 200
    assert bindings["items"] == "list with 1000 items"
