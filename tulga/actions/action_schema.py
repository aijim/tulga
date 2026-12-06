from dataclasses import dataclass, field
from typing import Callable

@dataclass
class Action:
    name: str
    execute: Callable
    required_arguments: tuple[str, ...] = ()
    precondition: Callable = field(default=lambda arguments: True)

    def validate(self, arguments):
        if not isinstance(arguments, dict) or any(k not in arguments for k in self.required_arguments):
            raise ValueError(f'missing arguments for {self.name}')
        if not self.precondition(arguments):
            raise ValueError(f'precondition failed for {self.name}')
