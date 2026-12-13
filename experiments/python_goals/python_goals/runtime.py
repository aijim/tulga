"""Synchronous Goal calls backed by native Python execution."""

from __future__ import annotations

import builtins
import inspect
import keyword
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import wraps
from threading import Lock
from typing import Any, Protocol, TypeAlias, get_type_hints
from uuid import uuid4

from typeguard import CollectionCheckStrategy, TypeCheckError, check_type


class GoalFailed(RuntimeError):
    """The model failed the Goal or proposed an invalid terminal action."""


class GoalBudgetExceeded(GoalFailed):
    """The invocation or its enclosing task has no model decisions left."""

    def __init__(self, scope: str, limit: int) -> None:
        self.scope = scope
        self.limit = limit
        super().__init__(f"{scope} budget of {limit} model decisions exhausted")


@dataclass(frozen=True)
class Execute:
    code: str


@dataclass(frozen=True)
class Finish:
    """Return the object in an existing local binding."""

    binding: str


@dataclass(frozen=True)
class Fail:
    reason: str


Decision: TypeAlias = Execute | Finish | Fail


@dataclass(frozen=True)
class Capability:
    name: str
    signature: str
    description: str


@dataclass(frozen=True)
class GoalContext:
    frame_id: str
    parent_id: str | None
    objective: str
    signature: str
    input_names: tuple[str, ...]
    capabilities: tuple[Capability, ...]
    bindings: dict[str, str]
    history: tuple[str, ...]
    steps_remaining: int
    task_steps_remaining: int


class ModelAdapter(Protocol):
    def next_action(self, context: GoalContext) -> Decision:
        """Choose the next action using the current invocation's context."""


@dataclass
class GoalFrame:
    id: str
    parent_id: str | None
    namespace: dict[str, Any]
    history: list[str] = field(default_factory=list)
    steps: int = 0


@dataclass
class _Task:
    runtime: GoalRuntime
    limit: int
    steps: int = 0
    lock: Lock = field(default_factory=Lock)

    def take_step(self) -> int:
        with self.lock:
            if self.steps >= self.limit:
                raise GoalBudgetExceeded("task", self.limit)
            self.steps += 1
            return self.limit - self.steps


_TASK: ContextVar[_Task | None] = ContextVar("goal_task", default=None)
_FRAME: ContextVar[GoalFrame | None] = ContextVar("goal_frame", default=None)
_INTERNAL_NAMES = {"__builtins__", "__name__"}


def _require_positive(name: str, value: int) -> None:
    if type(value) is not int or value < 1:
        raise ValueError(f"{name} must be a positive integer")


def _validate(name: str, value: Any, annotation: Any) -> None:
    try:
        check_type(value, annotation, collection_check_strategy=CollectionCheckStrategy.ALL_ITEMS)
    except TypeCheckError as error:
        raise TypeError(f"{name}: {error}") from error


def _binding_summary(value: Any) -> str:
    """Show small scalars and collection sizes without calling user repr methods."""
    kind = type(value)
    name = kind.__name__
    if kind is str:
        return repr(value[:160]) + ("…" if len(value) > 160 else "")
    if kind in (float, bool, type(None)) or (kind is int and value.bit_length() <= 128):
        return repr(value)
    if kind in (list, tuple, dict, set, frozenset, bytes):
        return f"{name} with {len(value)} items"
    return name


class GoalRuntime:
    """Run trusted Python cells from a host-provided synchronous model adapter."""

    def __init__(self, model: ModelAdapter, *, max_task_steps: int = 100) -> None:
        _require_positive("max_task_steps", max_task_steps)
        self.model = model
        self.max_task_steps = max_task_steps

    @contextmanager
    def task(self, *, max_steps: int | None = None) -> Iterator[None]:
        """Share a decision budget across the Goal calls in this context."""
        if _FRAME.get() is not None:
            raise RuntimeError("cannot start a new task from inside a Goal")
        limit = self.max_task_steps if max_steps is None else max_steps
        _require_positive("max_steps", limit)
        token = _TASK.set(_Task(self, limit))
        try:
            yield
        finally:
            _TASK.reset(token)

    def _solve(
        self,
        task: _Task,
        *,
        objective: str,
        signature: str,
        inputs: dict[str, Any],
        output_type: Any,
        capabilities: dict[str, Callable[..., Any]],
        descriptions: tuple[Capability, ...],
        max_steps: int,
    ) -> Any:
        parent = _FRAME.get()
        frame = GoalFrame(
            id=uuid4().hex,
            parent_id=parent.id if parent is not None else None,
            namespace={
                "__name__": "python_goals.cell",
                "__builtins__": vars(builtins).copy(),
                **capabilities,
                **inputs,
            },
        )
        token = _FRAME.set(frame)
        try:
            while frame.steps < max_steps:
                remaining = task.take_step()
                frame.steps += 1
                action = self.model.next_action(
                    GoalContext(
                        frame_id=frame.id,
                        parent_id=frame.parent_id,
                        objective=objective,
                        signature=signature,
                        input_names=tuple(inputs),
                        capabilities=descriptions,
                        bindings={
                            name: _binding_summary(value)
                            for name, value in frame.namespace.items()
                            if name not in _INTERNAL_NAMES and name not in capabilities
                        },
                        history=tuple(frame.history),
                        steps_remaining=max_steps - frame.steps,
                        task_steps_remaining=remaining,
                    )
                )
                if isinstance(action, Execute):
                    exec(action.code, frame.namespace, frame.namespace)
                    frame.history.append(action.code)
                elif isinstance(action, Finish):
                    if action.binding in _INTERNAL_NAMES or action.binding not in frame.namespace:
                        raise GoalFailed(f"unknown result binding {action.binding!r}")
                    result = frame.namespace[action.binding]
                    _validate("return value", result, output_type)
                    return result
                elif isinstance(action, Fail):
                    raise GoalFailed(action.reason)
                else:
                    raise GoalFailed("model must return Execute, Finish, or Fail")
            raise GoalBudgetExceeded("invocation", max_steps)
        finally:
            _FRAME.reset(token)
            # Drop our references without clearing globals a returned function may own.
            frame.namespace = {}
            frame.history.clear()


def goal(
    fn: Callable[..., Any] | None = None,
    *,
    capabilities: Iterable[Callable[..., Any]] = (),
    max_steps: int = 20,
):
    """Declare a synchronous callable whose body is supplied by the active runtime."""
    _require_positive("max_steps", max_steps)
    exposed: dict[str, Callable[..., Any]] = {}
    descriptions = []
    for capability in capabilities:
        if not callable(capability) or inspect.iscoroutinefunction(capability):
            raise TypeError("capabilities must be synchronous callables")
        name = getattr(capability, "__name__", type(capability).__name__)
        if not name.isidentifier() or keyword.iskeyword(name) or name in _INTERNAL_NAMES:
            raise ValueError(f"invalid capability name {name!r}")
        if name in exposed:
            raise ValueError(f"duplicate capability name {name!r}")
        exposed[name] = capability
        descriptions.append(
            Capability(name, str(inspect.signature(capability)), inspect.getdoc(capability) or "")
        )
    capability_specs = tuple(descriptions)

    def decorate(func: Callable[..., Any]):
        if inspect.iscoroutinefunction(func) or inspect.isasyncgenfunction(func):
            raise TypeError("goals must be synchronous functions")
        objective = inspect.getdoc(func)
        if not objective:
            raise ValueError("a Goal requires an objective docstring")
        signature = inspect.signature(func)
        hints = get_type_hints(func, include_extras=True)
        if set(signature.parameters) - hints.keys() or "return" not in hints:
            raise TypeError("Goal parameters and return value must be annotated")
        collisions = signature.parameters.keys() & (_INTERNAL_NAMES | exposed.keys())
        if collisions:
            raise ValueError(f"Goal input shadows an execution name: {sorted(collisions)}")
        annotations = {}
        for name, parameter in signature.parameters.items():
            annotation = hints[name]
            if parameter.kind == inspect.Parameter.VAR_POSITIONAL:
                annotation = tuple[annotation, ...]
            elif parameter.kind == inspect.Parameter.VAR_KEYWORD:
                annotation = dict[str, annotation]
            annotations[name] = annotation

        @wraps(func)
        def invoke(*args, **kwargs):
            bound = signature.bind(*args, **kwargs)
            bound.apply_defaults()
            for name, value in bound.arguments.items():
                _validate(f"argument {name!r}", value, annotations[name])
            task = _TASK.get()
            if task is None:
                raise RuntimeError("call Goals inside GoalRuntime.task()")
            return task.runtime._solve(
                task,
                objective=objective,
                signature=str(signature),
                inputs=bound.arguments,
                output_type=hints["return"],
                capabilities=exposed,
                descriptions=capability_specs,
                max_steps=max_steps,
            )

        return invoke

    return decorate if fn is None else decorate(fn)
