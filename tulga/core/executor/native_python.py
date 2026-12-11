"""Injected computation backend for the Plan executor; isolated or trusted offline."""

import hashlib
import json
from tulga.contracts.frames import ExecutionError
from tulga.contracts.transitions import Complete, Fail
from tulga.contracts.validation import (
    validate_value,
    validate_type,
    validate_collection,
    CollectionLimitError,
    DEFAULT_MAX_COLLECTION,
)
from tulga.core.information_manager import unknown_metadata
from .execution_partition import validate_python, json_value


class NativePythonExecutor:
    """The transport is injected; this core module has no concrete adapter import.

    The host supplies a transport that enforces an isolation profile per call,
    or explicitly attests to trusted offline inputs. Core owns neither sandbox
    implementation nor scheduling. No trusted fallback is implicit.
    """

    def __init__(self, transport, *, trusted_offline=False):
        self.isolation_profile = getattr(transport, "isolation_profile", None)
        if self.isolation_profile is not None and (
            not isinstance(self.isolation_profile, str) or not self.isolation_profile
        ):
            raise ValueError("transport isolation profile must be a nonempty string")
        if trusted_offline is not True and not self.isolation_profile:
            raise ValueError(
                "native computation requires an isolated transport or explicit trusted_offline=True"
            )
        self.transport = transport

    def execute(
        self,
        source,
        inputs,
        output_types,
        metadata=None,
        *,
        max_collection=DEFAULT_MAX_COLLECTION,
    ):
        digest = hashlib.sha256(source.encode()).hexdigest()
        try:
            validate_python(source)
            json_value(inputs)
            from .execution_partition import BUILTINS, PRIMITIVES, LEGACY_HELPERS

            if set(inputs) & (set(BUILTINS) | PRIMITIVES | LEGACY_HELPERS) or any(
                n.startswith("_") for n in inputs
            ):
                raise ValueError("native input name shadows a reserved name")
            for kind in output_types.values():
                validate_type(kind)
            if not output_types or any(
                not name.isidentifier() or name.startswith("_") for name in output_types
            ):
                raise ValueError("native outputs require explicit local names")
            detached = json.loads(json.dumps(inputs, allow_nan=False))
            response = self.transport(source, detached, tuple(output_types))
            if response.get("error"):
                return Fail(
                    ExecutionError(
                        response.get("code", "native_python_error"),
                        response["error"],
                        effect_status="none",
                    )
                )
            isolation = response.get("isolation", {})
            if self.isolation_profile and (
                not isinstance(isolation, dict)
                or isolation.get("profile") != self.isolation_profile
            ):
                return Fail(
                    ExecutionError(
                        "native_isolation_unavailable",
                        "required worker isolation was not confirmed",
                        effect_status="none",
                    )
                )
            outputs = response["outputs"]
            if set(outputs) != set(output_types):
                raise ValueError(
                    "native output names do not match the declared contract"
                )
            json_value(outputs)
            for name, kind in output_types.items():
                validate_value(kind, outputs[name])
                validate_collection(
                    outputs[name], max_collection, location=f"outputs[{name!r}]"
                )
            derived = unknown_metadata(metadata or {})
            derived["provenance"] = {
                **derived["provenance"],
                "computation": {
                    "backend": self.isolation_profile or "trusted-offline-cpython",
                    "source_sha256": digest,
                    "binding_semantics": "copy_on_write",
                    "inputs": {
                        k: v.get("value_id") for k, v in (metadata or {}).items()
                    },
                    "usage": response.get("usage", {}),
                    **({"isolation": isolation} if self.isolation_profile else {}),
                },
            }
            return Complete(
                outputs,
                output_types,
                output_metadata={name: derived for name in outputs},
            )
        except CollectionLimitError as exc:
            return Fail(
                ExecutionError(
                    "collection_limit_exceeded", str(exc), effect_status="none"
                )
            )
        except (
            ValueError,
            TypeError,
            KeyError,
            SyntaxError,
            RecursionError,
            OSError,
        ) as exc:
            return Fail(
                ExecutionError(
                    "native_validation_error", str(exc), effect_status="none"
                )
            )
