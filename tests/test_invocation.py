import gc
import inspect
import weakref
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Callable

import pytest

from tulga import GoalBudgetExceeded, GoalFailed, configure, context, goal


def cell(code):
    return {"kind": "execute", "code": code}


def done(name):
    return {"kind": "return", "name": name}


def fail(reason):
    return {"kind": "fail", "reason": reason}


def script(*actions):
    iterator = iter(actions)
    return lambda prompt: next(iterator)


def test_python_signature_defaults_annotations_and_variadics():
    @goal
    def calculate(x: int, /, *rest: int, factor: int = 2, **more: int) -> int:
        """Compute a number."""

    assert (
        str(inspect.signature(calculate))
        == "(x: int, /, *rest: int, factor: int = 2, **more: int) -> int"
    )
    assert inspect.getdoc(calculate) == "Compute a number."
    with context(
        model=script(
            cell("result = (x + sum(rest) + sum(more.values())) * factor"),
            done("result"),
        )
    ):
        with pytest.raises(TypeError, match="positional only"):
            calculate(x=4)
        with pytest.raises(TypeError, match="argument 'rest'"):
            calculate(1, "bad")
        with pytest.raises(TypeError, match="argument 'more'"):
            calculate(1, extra="bad")
        assert calculate(1, 2, extra=3) == 12


def test_explicit_objects_functions_and_native_references():
    policy = {"tax": 2}

    @goal(namespace={"policy": policy})
    def adjust(items: list[int], fn: Callable[[int], int]) -> list[int]:
        """Update the given list."""

    with context(
        model=script(cell("items[0] = fn(items[0]) * policy['tax']"), done("items"))
    ):
        items = [3]
        returned = adjust(items, lambda x: x + 1)
    assert returned is items and items == [8]


def test_cells_persist_functions_access_names_and_can_outlive_invocation():
    @goal
    def factory(base: int) -> Callable[[int], int]:
        """Return an adder."""

    with context(
        model=script(
            cell("def add(x): return x + base + offset"),
            cell("offset = 3"),
            done("add"),
        )
    ):
        add = factory(2)
    assert add(5) == 10


def test_default_configuration_and_independent_invocations():
    @goal
    def label(number: int) -> int:
        """Return a number."""

    seen = []

    def model(prompt):
        seen.append(prompt["variables"].copy())
        if "private" not in prompt["variables"]:
            return cell("assert 'secret' not in globals(); private = number * 3")
        return done("private")

    secret = "host local"
    assert secret
    configure(model=model)
    try:
        assert label(2) == 6
        with context(model=script(done("number"))):
            assert label(9) == 9
        assert label(7) == 21
    finally:
        configure(model=None)
    assert "private" not in seen[0] and "private" not in seen[2]


def test_python_calls_nested_goals_through_ordinary_function():
    @goal
    def select(expenses: list[dict], threshold: int) -> list[int]:
        """Return eligible IDs."""

    def total(expenses, threshold):
        matches = set(select(expenses, threshold))
        return sum(x["amount"] for x in expenses if x["id"] in matches)

    @goal(namespace={"total": total})
    def process(expenses: list[dict], threshold: int) -> dict:
        """Make a reimbursement report."""

    actions = script(
        cell("phase = 'parent'; amount = total(expenses, threshold)"),
        cell(
            "assert 'phase' not in globals(); ids = [x['id'] for x in expenses if x['amount'] < threshold]"
        ),
        done("ids"),
        cell("result = {'phase': phase, 'amount': amount}"),
        done("result"),
    )
    with context(model=actions):
        assert process([{"id": 1, "amount": 9}, {"id": 2, "amount": 24}], 20) == {
            "phase": "parent",
            "amount": 9,
        }


def test_nested_failure_propagates_and_caller_may_retry():
    @goal
    def child() -> int:
        """Child."""

    @goal(namespace={"child": child})
    def parent() -> int:
        """Parent."""

    with context(model=script(cell("answer = child()"), fail("missing record"))):
        with pytest.raises(GoalFailed, match="missing record"):
            parent()

    def retry():
        try:
            return parent()
        except GoalFailed:
            return parent()

    with context(
        model=script(
            cell("marker = True"),
            fail("retry"),
            cell("assert 'marker' not in globals(); result = 4"),
            done("result"),
        )
    ):
        assert retry() == 4


def test_shared_budget_limits_children_and_nested_context_cannot_reset_it():
    @goal
    def child() -> int:
        """Child."""

    def ordinary():
        with context(max_steps=100):
            return child()

    @goal(namespace={"ordinary": ordinary})
    def parent() -> int:
        """Parent."""

    with context(
        max_steps=2, model=script(cell("result = ordinary()"), cell("result = 2"))
    ):
        with pytest.raises(GoalBudgetExceeded) as exc:
            parent()
    assert (exc.value.scope, exc.value.limit) == ("shared", 2)


def test_invocation_limit_includes_rejections():
    @goal(max_steps=1)
    def f() -> int:
        """Result."""

    with (
        context(model=script({"junk": True})),
        pytest.raises(GoalBudgetExceeded) as exc,
    ):
        f()
    assert exc.value.scope == "invocation"


def test_context_budget_shared_by_sequential_calls():
    @goal
    def f(value: int) -> int:
        """Return the value."""

    with context(max_steps=1, model=script(done("value"))):
        assert f(7) == 7
        with pytest.raises(GoalBudgetExceeded, match="shared"):
            f(8)


def test_independent_threads_share_configuration_but_not_invocations():
    @goal
    def f(value: int) -> int:
        """Return the value."""

    barrier = Barrier(2, timeout=5)

    def model(prompt):
        values = prompt["variables"]
        if "local" in values:
            return done("local")
        barrier.wait()
        return cell("local = value * 2")

    configure(model=model, max_steps=2)
    try:
        with ThreadPoolExecutor(2) as workers:
            assert list(workers.map(f, (3, 9))) == [6, 18]
    finally:
        configure(model=None, max_steps=100)


@pytest.mark.parametrize("terminal", [done("answer"), fail("stop")])
def test_cleanup_leaves_no_runtime_owned_reference(terminal):
    class Item:
        pass

    references = []

    def make():
        obj = Item()
        references.append(weakref.ref(obj))
        return obj

    @goal(namespace={"make": make})
    def f(answer: int) -> int:
        """Try to return a number."""

    def invoke():
        with context(model=script(cell("item = make()"), terminal)):
            try:
                assert f(7) == 7
            except GoalFailed:
                assert terminal["kind"] == "fail"

    invoke()
    gc.collect()
    assert references[0]() is None
