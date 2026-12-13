"""Execute model-directed functions through native Python calls and namespaces."""

import ast
import asyncio
import builtins
import inspect
import keyword
import logging
from collections.abc import Mapping
from contextlib import contextmanager
from functools import wraps
from time import monotonic
from typing import get_type_hints
from uuid import uuid4

from typeguard import CollectionCheckStrategy, TypeCheckError, check_type

from .configuration import (
    GoalBudgetExceeded,
    GoalFailed,
    invocation_settings,
    positive_integer,
    reserve_decision,
)
from .model import InvalidAction, parse_action
from .presentation import INTERNAL_NAMES, model_context

_CELL_FILENAME = "<tulga>"
_DIAGNOSTIC_LIMIT = 480
_OUTPUT_LIMIT = 1500
_CORRECTABLE = (
    ArithmeticError,
    AttributeError,
    LookupError,
    NameError,
    TypeError,
    ValueError,
)
_LOG = logging.getLogger(__name__)


def _short(text, limit):
    return text if len(text) <= limit else text[:limit] + "…"


class _CellOutput:
    """Capture ordinary cell print output without redirecting process stdout."""

    def __init__(self):
        self.text = ""
        self.truncated = False

    def write(self, text):
        space = _OUTPUT_LIMIT - len(self.text)
        self.text += text[:space]
        self.truncated |= len(text) > space

    def flush(self):
        pass

    def print(self, *values, sep=" ", end="\n", file=None, flush=False):
        builtins.print(
            *values, sep=sep, end=end, file=self if file is None else file, flush=flush
        )

    def take(self):
        text = self.text + ("\n[output truncated]" if self.truncated else "")
        self.text = ""
        self.truncated = False
        return text


def _trace(callback, goal_name, invocation_id):
    def emit(event, **details):
        if callback is not None:
            try:
                callback(
                    dict(
                        event=event,
                        function=goal_name,
                        invocation_id=invocation_id,
                        **details,
                    )
                )
            except Exception:
                # Telemetry must not replace the Goal's return, error or cancellation.
                _LOG.warning("Tulga trace callback failed")

    return emit


def _validate(value, annotation):
    check_type(
        value, annotation, collection_check_strategy=CollectionCheckStrategy.ALL_ITEMS
    )


def _diagnostic(error):
    args = BaseException.args.__get__(error)
    detail = _short(args[0], _DIAGNOSTIC_LIMIT) if args and type(args[0]) is str else ""
    return type(error).__name__ + (f": {detail}" if detail else "")


def _correctable(error):
    if isinstance(error, SyntaxError):
        return error.filename == _CELL_FILENAME
    if isinstance(error, _CORRECTABLE):
        traceback = error.__traceback__
        while traceback.tb_next is not None:
            traceback = traceback.tb_next
        # Failures originating in host operations or a nested Goal propagate.
        return traceback.tb_frame.f_code.co_filename == _CELL_FILENAME
    return False


def _sync_cell(code, namespace):
    try:
        exec(
            compile(code, _CELL_FILENAME, "exec", dont_inherit=True),
            namespace,
            namespace,
        )
    finally:
        del namespace


async def _async_cell(code, namespace):
    compiled = compile(
        code, _CELL_FILENAME, "exec", ast.PyCF_ALLOW_TOP_LEVEL_AWAIT, dont_inherit=True
    )
    try:
        result = eval(compiled, namespace, namespace)
        if inspect.isawaitable(result):
            await result
    finally:
        del namespace


def _check_deadline(deadline):
    if deadline is not None and monotonic() >= deadline:
        raise TimeoutError("Goal timed out")


def _sync_result(result, name):
    if inspect.isawaitable(result):
        if inspect.iscoroutine(result):
            result.close()
        raise TypeError(f"a synchronous Goal requires a synchronous {name}")
    return result


async def _async_result(result, name):
    if not inspect.isawaitable(result):
        raise TypeError(f"an asynchronous Goal requires an awaitable {name} result")
    return await result


def _prepare_action(response, namespace, annotation, history, trace):
    try:
        kind, value = parse_action(response)
    except InvalidAction as error:
        history.append({"status": "rejected_action", "error": _diagnostic(error)})
        trace("action_received", kind="invalid")
        return "continue", None
    trace("action_received", kind=kind)
    if kind == "return":
        if value in INTERNAL_NAMES or value not in namespace:
            history.append(
                {
                    "status": "rejected_return",
                    "error": "Return an existing variable shown in context.",
                }
            )
            return "continue", None
        result = namespace[value]
        try:
            _validate(result, annotation)
        except TypeCheckError as error:
            history.append(
                {
                    "status": "rejected_return",
                    "error": _short(str(error), _DIAGNOSTIC_LIMIT),
                }
            )
            return "continue", None
        return "return", result
    if kind == "fail":
        raise GoalFailed(_short(value, _DIAGNOSTIC_LIMIT))
    return "execute", value


@contextmanager
def _observe_cell(code, output, history, trace):
    trace("cell_started")
    try:
        yield
    except BaseException as error:
        trace("cell_failed", error_type=type(error).__name__)
        if not _correctable(error):
            raise
        history.append(
            {
                "status": "cell_error",
                "code": _short(code, 1000),
                "output": output.take(),
                "error": _diagnostic(error),
            }
        )
    else:
        history.append(
            {"status": "executed", "code": _short(code, 1000), "output": output.take()}
        )
        trace("cell_completed")


def goal(fn=None, *, namespace=None, max_steps=20):
    """Declare a model-driven function. Generated cells execute trusted Python.

    Explicit namespace bindings are shallow-copied for each call. Arguments and
    exposed values retain ordinary Python identity and mutation semantics.
    """
    positive_integer("max_steps", max_steps)
    if namespace is not None and not isinstance(namespace, Mapping):
        raise TypeError("namespace must be a mapping of names to Python objects")
    exposed = dict(namespace) if namespace is not None else {}
    exposed_names = tuple(exposed)
    if any(
        type(name) is not str
        or not name.isidentifier()
        or keyword.iskeyword(name)
        or name in INTERNAL_NAMES
        for name in exposed
    ):
        raise ValueError("namespace keys must be non-reserved Python names")

    def decorate(func):
        if (
            not inspect.isfunction(func)
            or inspect.isgeneratorfunction(func)
            or inspect.isasyncgenfunction(func)
        ):
            raise TypeError("goal requires a regular function or coroutine function")
        objective = inspect.getdoc(func)
        if not objective:
            raise ValueError("a Goal requires an objective docstring")
        signature = inspect.signature(func)
        annotations = get_type_hints(func, include_extras=True)
        if (
            set(signature.parameters) - annotations.keys()
            or "return" not in annotations
        ):
            raise TypeError("Goal parameters and return value must be annotated")
        if signature.parameters.keys() & (exposed.keys() | INTERNAL_NAMES):
            raise ValueError(
                "Goal parameters must not shadow explicit or internal namespace names"
            )
        inputs = tuple(signature.parameters)
        output_type = annotations["return"]
        validation = {}
        for name, parameter in signature.parameters.items():
            annotation = annotations[name]
            if parameter.kind == inspect.Parameter.VAR_POSITIONAL:
                annotation = tuple[annotation, ...]
            elif parameter.kind == inspect.Parameter.VAR_KEYWORD:
                annotation = dict[str, annotation]
            validation[name] = annotation

        @contextmanager
        def invocation(args, kwargs):
            bound = signature.bind(*args, **kwargs)
            bound.apply_defaults()
            for name, value in bound.arguments.items():
                try:
                    _validate(value, validation[name])
                except TypeCheckError as error:
                    raise TypeError(f"argument {name!r}: {error}") from error
            with invocation_settings() as settings:
                if settings.model is None:
                    raise RuntimeError(
                        "configure a Tulga model with configure() or context()"
                    )
                output = _CellOutput()
                names = {
                    "__name__": "tulga.cell",
                    "__builtins__": {**vars(builtins), "print": output.print},
                    **exposed,
                    **bound.arguments,
                }
                history = []
                trace = _trace(
                    settings.trace,
                    func.__qualname__,
                    uuid4().hex if settings.trace else None,
                )
                trace("invocation_started")
                try:
                    yield settings, names, history, output, trace
                except asyncio.CancelledError:
                    trace("invocation_cancelled")
                    raise
                except BaseException as error:
                    trace("invocation_failed", error_type=type(error).__name__)
                    raise
                else:
                    trace("invocation_returned")
                finally:
                    # Returned functions may still own these globals. Drop only our references.
                    del names, bound, history, output

        def request(settings, names, history, step, trace, deadline):
            shared = reserve_decision()
            prompt = model_context(
                func,
                signature,
                objective,
                names,
                history,
                settings,
                inputs,
                (max_steps - step, shared),
                exposed_names,
            )
            _check_deadline(deadline)
            trace("model_requested", step=step)
            return settings.model(prompt)

        @wraps(func)
        def sync_call(*args, **kwargs):
            with invocation(args, kwargs) as (settings, names, history, output, trace):
                deadline = (
                    monotonic() + settings.timeout
                    if settings.timeout is not None
                    else None
                )

                try:
                    execute = settings.executor or _sync_cell
                    for step in range(1, max_steps + 1):
                        _check_deadline(deadline)
                        response = _sync_result(
                            request(settings, names, history, step, trace, deadline),
                            "model",
                        )
                        _check_deadline(deadline)
                        kind, value = _prepare_action(
                            response, names, output_type, history, trace
                        )
                        if kind == "return":
                            _check_deadline(deadline)
                            return value
                        if kind == "execute":
                            with _observe_cell(value, output, history, trace):
                                _sync_result(execute(value, names), "executor")
                            _check_deadline(deadline)
                    raise GoalBudgetExceeded("invocation", max_steps)
                finally:
                    del names, history, output

        async def async_solve(settings, names, history, output, trace, deadline):
            try:
                execute = settings.executor or _async_cell
                for step in range(1, max_steps + 1):
                    _check_deadline(deadline)
                    response = await _async_result(
                        request(settings, names, history, step, trace, deadline),
                        "model",
                    )
                    _check_deadline(deadline)
                    kind, value = _prepare_action(
                        response, names, output_type, history, trace
                    )
                    if kind == "return":
                        _check_deadline(deadline)
                        return value
                    if kind == "execute":
                        with _observe_cell(value, output, history, trace):
                            await _async_result(execute(value, names), "executor")
                        _check_deadline(deadline)
                raise GoalBudgetExceeded("invocation", max_steps)
            finally:
                del names, history, output

        @wraps(func)
        async def async_call(*args, **kwargs):
            with invocation(args, kwargs) as (settings, names, history, output, trace):
                try:
                    deadline = (
                        monotonic() + settings.timeout
                        if settings.timeout is not None
                        else None
                    )
                    solve = async_solve(
                        settings, names, history, output, trace, deadline
                    )
                    if settings.timeout is None:
                        return await solve
                    if hasattr(asyncio, "timeout"):
                        async with asyncio.timeout(settings.timeout):
                            return await solve
                    return await asyncio.wait_for(solve, settings.timeout)
                finally:
                    del names, history, output

        wrapper = async_call if inspect.iscoroutinefunction(func) else sync_call
        wrapper.__signature__ = signature
        return wrapper

    return decorate(fn) if fn is not None else decorate
