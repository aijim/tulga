"""Provider-neutral model records."""

from dataclasses import dataclass


class IncompleteModelResponse(ValueError):
    """Provider returned a response that cannot be used as a decision."""

    def __init__(self, message, raw):
        super().__init__(message)
        self.raw = raw


@dataclass
class ModelResponse:
    text: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    latency_seconds: float = 0.0
    raw: dict | None = None
    tool_calls: list | None = None


__all__ = ["IncompleteModelResponse", "ModelResponse"]
