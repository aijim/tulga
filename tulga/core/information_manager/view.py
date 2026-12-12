from dataclasses import dataclass, field
import json, re
from tulga.contracts import FrozenMap, thaw
from tulga.contracts.validation import (
    DEFAULT_MAX_COLLECTION,
    validate_collection,
    OperationPreparationError,
)
from .paths import get_path
from .references import _NAME, parse_reference, reference_expression, argument_location
from .coverage import (
    project_coverage,
    unknown_metadata,
    normalize_coverage,
    normalize_sources,
)


@dataclass(frozen=True)
class InformationView:
    """One authorized frame view. Values are detached only when consumed."""

    values: FrozenMap = field(default_factory=FrozenMap)
    bound_values: FrozenMap = field(default_factory=FrozenMap)
    refs: FrozenMap = field(default_factory=FrozenMap)
    execution_evidence: FrozenMap = field(default_factory=FrozenMap)
    max_collection: int = DEFAULT_MAX_COLLECTION

    def __post_init__(self):
        validate_collection([], self.max_collection)
        for field_name in ("values", "bound_values", "refs", "execution_evidence"):
            value = getattr(self, field_name)
            if not isinstance(value, FrozenMap):
                object.__setattr__(self, field_name, FrozenMap(value))

    def resolve(self, value, *, location="arguments"):
        try:
            reference = parse_reference(value)
        except ValueError as exc:
            raise OperationPreparationError(f"{location}: {exc}") from exc
        if reference:
            name, path = reference
            if name not in self.bound_values:
                raise OperationPreparationError(
                    f"{location}: unknown or invalid information binding. Use a visible local binding, "
                    "or prefix a literal leading dollar with $$."
                )
            try:
                return get_path(thaw(self.bound_values[name]), path)
            except ValueError as exc:
                raise OperationPreparationError(
                    f"{location}: binding {reference_expression(name)}: {exc}"
                ) from exc
        if isinstance(value, str) and value.startswith("$$"):
            return value[1:]
        if isinstance(value, dict):
            return {
                key: self.resolve(item, location=argument_location(location, key))
                for key, item in value.items()
            }
        if isinstance(value, list):
            return [
                self.resolve(item, location=argument_location(location, i))
                for i, item in enumerate(value)
            ]
        return value

    def transfer(self, values):
        """Return resolved arguments and identity aliases for whole local bindings."""
        resolved, refs = {}, {}
        for key, value in values.items():
            resolved[key] = self.resolve(
                value, location=argument_location("inputs", key)
            )
            if (reference := parse_reference(value)) and not reference[1]:
                name = reference[0]
                if name in self.refs:
                    refs[key] = name
        return resolved, refs

    def metadata(self, value):
        """Describe authorized source dependencies before references become values."""
        annotations, sources = [], []

        def visit(item, target=()):
            reference = parse_reference(item)
            if reference:
                name, path = reference
                self.resolve(item)
                descriptor = self.values.get(name, FrozenMap())
                identity = self.refs.get(name, descriptor.get("value_id"))
                origins = (
                    [{"value_id": identity, "path": path}]
                    if identity is not None
                    else thaw(descriptor.get("provenance", {})).get("sources", [])
                )
                for source in origins:
                    if source not in sources:
                        sources.append(source)
                coverage = project_coverage(descriptor.get("coverage", ()), path)
                for annotation in coverage or [
                    {"path": [], "status": "unknown", "scope": None}
                ]:
                    # A stored identity names this exact selected value. Without
                    # one, provenance names whole-value dependencies, not the
                    # dependencies of every annotated child path. Keep those
                    # globally rather than broadcasting them across the tree.
                    local_origins = (
                        origins if identity is not None or not coverage else []
                    )
                    annotations.append(
                        {
                            **annotation,
                            "path": [*target, *annotation["path"]],
                            "sources": [*annotation.get("sources", []), *local_origins],
                        }
                    )
            elif isinstance(item, dict):
                for key, part in item.items():
                    visit(part, (*target, key))
            elif isinstance(item, list):
                for index, part in enumerate(item):
                    visit(part, (*target, index))

        visit(value)
        return {
            "coverage": normalize_coverage(annotations),
            "provenance": {"sources": normalize_sources(sources)},
        }


def output_binding_id(child_id, name):
    if not re.fullmatch(r"frame-\d+-[a-f0-9]+", child_id):
        return f"output:{child_id}:{name}"
    suffix = f"_{name}" if _NAME.fullmatch(name) else f"_key_{name.encode().hex()}"
    return (
        child_id.replace("-", "_")
        + ("_field" if _NAME.fullmatch(name) else "_encoded")
        + suffix
    )


__all__ = ["InformationView", "output_binding_id"]
