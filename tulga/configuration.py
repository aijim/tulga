"""Host settings and decision limits, inherited through normal Python calls."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from math import isfinite
from threading import Lock


class GoalFailed(RuntimeError):
    """The model explicitly failed the objective, or execution cannot continue."""


class GoalBudgetExceeded(GoalFailed):
    """No model decisions remain for this invocation or shared scope."""

    def __init__(self, scope: str, limit: int):
        self.scope = scope
        self.limit = limit
        super().__init__(f"{scope} limit of {limit} model decisions exhausted")


def positive_integer(name, value):
    if type(value) is not int or value < 1:
        raise ValueError(f"{name} must be a positive integer")


@dataclass(frozen=True)
class _Settings:
    model: object = None
    max_steps: int = 100
    context_builder: object = None
    summarize: object = None
    max_context_bytes: int = 16_384
    instructions: str = ""
    timeout: float | None = None
    executor: object = None
    trace: object = None

    def __post_init__(self):
        positive_integer("max_steps", self.max_steps)
        positive_integer("max_context_bytes", self.max_context_bytes)
        if self.timeout is not None and (
            type(self.timeout) not in (float, int)
            or not 0 < self.timeout <= 1e100
            or not isfinite(self.timeout)
        ):
            raise ValueError("timeout must be a finite positive number of seconds")
        if type(self.instructions) is not str:
            raise TypeError("instructions must be a string")
        for name in ("model", "context_builder", "summarize", "executor", "trace"):
            value = getattr(self, name)
            if value is not None and not callable(value):
                raise TypeError(f"{name} must be callable")


_defaults = _Settings()
_lock = Lock()
_settings = ContextVar("tulga_settings", default=None)
_budgets = ContextVar("tulga_budgets", default=())


@dataclass(eq=False)
class _Budget:
    limit: int
    used: int = 0


def configure(**settings):
    """Update process defaults for calls outside an existing context."""
    global _defaults
    with _lock:
        _defaults = replace(_defaults, **settings)


@contextmanager
def context(**settings):
    """Temporarily override settings and share decisions among calls in this context.

    An explicit max_steps in an inner context adds another limit. All decisions
    still count against the enclosing limits.
    """
    current = _settings.get()
    configured = replace(current if current is not None else _defaults, **settings)
    budgets = _budgets.get()
    if not budgets or "max_steps" in settings:
        budgets += (_Budget(configured.max_steps),)
    settings_token = _settings.set(configured)
    budgets_token = _budgets.set(budgets)
    try:
        yield
    finally:
        _budgets.reset(budgets_token)
        _settings.reset(settings_token)


@contextmanager
def invocation_settings():
    if _settings.get() is None:
        with context():
            yield _settings.get()
    else:
        yield _settings.get()


def reserve_decision():
    # A single lock makes checking and charging all inherited limits atomic.
    with _lock:
        budgets = _budgets.get()
        for budget in budgets:
            if budget.used >= budget.limit:
                raise GoalBudgetExceeded("shared", budget.limit)
        for budget in budgets:
            budget.used += 1
        return min(budget.limit - budget.used for budget in budgets)
