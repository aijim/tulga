"""Best-effort secret removal for diagnostic records, never for runtime state."""

import ast
import json
import os
import re

_MARK = "[REDACTED]"
_CREDENTIAL_FIELD = (
    r"(?:[a-z0-9]+[_-])*(?:authorization|cookie|api[_-]?key|"
    r"access[_-]?token|refresh[_-]?token|token|password|passwd|secret)"
)
_SENSITIVE = re.compile(r"(?i)^(?:" + _CREDENTIAL_FIELD + r"|headers)$")
_KEY = re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b")
_MASKED_KEY = re.compile(r"\bsk-(?:proj-)?\*{4,}[A-Za-z0-9_-]*")
_BEARER = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
_JWT = re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b")
_ASSIGN = re.compile(
    r"(?i)(\b" + _CREDENTIAL_FIELD + r'["\']?\s*[:=]\s*)'
    r'(?:"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[^\s,;"\'{}\[\]]+)'
)


def _secret_text(value, secrets):
    for secret in secrets:
        if len(secret) >= 8:
            value = value.replace(secret, _MARK)
        else:
            value = re.sub(
                r"(?<!\w)" + re.escape(secret) + r"(?!\w)", lambda _: _MARK, value
            )
    value = _MASKED_KEY.sub(_MARK, value)
    value = _KEY.sub(_MARK, value)
    # Credential aliases need not be named access_token. Recognize the JWT
    # envelope in diagnostic data and source literals without altering requests.
    value = _JWT.sub(_MARK, value)
    return _BEARER.sub("Bearer " + _MARK, value)


def _text(value, secrets):
    return _ASSIGN.sub(_redact_assignment, _secret_text(value, secrets))


def _python_source(source, secrets):
    """Redact data literals, never replace a Python reference with regex text.

    Preserve exact bytes if unchanged; changed source is a diagnostic, not replay
    evidence. Unknown/invalid source that needs masking is explicitly omitted.
    """
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        credential_assignment = re.search(
            r"(?i)\b" + _CREDENTIAL_FIELD + r"[\"']?\s*[:=]", source
        )
        if _text(source, secrets) != source or credential_assignment:
            return "# [REDACTED] source omitted; exact replay unavailable"
        return source

    class Literals(ast.NodeTransformer):
        def __init__(self, sensitive=False):
            self.sensitive = sensitive

        def visit_Constant(self, node):
            if not isinstance(node.value, str):
                return node
            value = _MARK if self.sensitive else _clean(node.value, secrets)
            return (
                ast.copy_location(ast.Constant(value), node)
                if value != node.value
                else node
            )

        def visit_JoinedStr(self, node):
            if self.sensitive:
                return ast.copy_location(ast.Constant(_MARK), node)
            return self.generic_visit(node)

        def visit_Dict(self, node):
            for i, (key, value) in enumerate(zip(node.keys, node.values)):
                sensitive = (
                    isinstance(key, ast.Constant)
                    and isinstance(key.value, str)
                    and _SENSITIVE.match(key.value)
                )
                # Keys describe structure. Only known secrets in keys are masked.
                node.keys[i] = Literals().visit(key) if key is not None else None
                node.values[i] = Literals(bool(sensitive) or self.sensitive).visit(
                    value
                )
            return node

        def visit_Subscript(self, node):
            node.value = self.visit(node.value)
            node.slice = Literals().visit(node.slice)
            return node

        def visit_Call(self, node):
            if (
                isinstance(node.func, ast.Name)
                and node.func.id == "plan"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
            ):
                original = node.args[0]
                node.args[0] = ast.copy_location(
                    ast.Constant(_python_source(original.value, secrets)), original
                )
                node.args[1:] = [self.visit(arg) for arg in node.args[1:]]
                for item in node.keywords:
                    item.value = self.visit(item.value)
                return node
            # Getter keys are schema references, not credential literals.
            if isinstance(node.func, ast.Attribute) and node.func.attr == "get":
                node.func = self.visit(node.func)
                node.args = [
                    Literals().visit(arg) if i == 0 else self.visit(arg)
                    for i, arg in enumerate(node.args)
                ]
            else:
                node.func = self.visit(node.func)
                node.args = [
                    (
                        Literals().visit(arg)
                        if i == 0
                        and isinstance(node.func, ast.Name)
                        and node.func.id == "call"
                        else self.visit(arg)
                    )
                    for i, arg in enumerate(node.args)
                ]
            for item in node.keywords:
                item.value = Literals(
                    self.sensitive or bool(_SENSITIVE.match(item.arg or ""))
                ).visit(item.value)
            return node

        def visit_Assign(self, node):
            sensitive = any(
                isinstance(target, ast.Name) and _SENSITIVE.match(target.id)
                for target in node.targets
            )
            node.value = Literals(self.sensitive or bool(sensitive)).visit(node.value)
            return node

        def visit_AnnAssign(self, node):
            sensitive = isinstance(node.target, ast.Name) and _SENSITIVE.match(
                node.target.id
            )
            if node.value is not None:
                node.value = Literals(self.sensitive or bool(sensitive)).visit(
                    node.value
                )
            return node

    original = ast.dump(tree, include_attributes=False)
    transformed = Literals().visit(tree)
    # Comments are not executed; remove them if their diagnostic text needs
    # masking, without running an assignment regex over executable expressions.
    import io, tokenize

    try:
        comment_changed = any(
            token.type == tokenize.COMMENT
            and _text(token.string, secrets) != token.string
            for token in tokenize.generate_tokens(io.StringIO(source).readline)
        )
        if (
            ast.dump(transformed, include_attributes=False) == original
            and not comment_changed
        ):
            result = source
        else:
            result = ast.unparse(ast.fix_missing_locations(transformed))
        # A recognizable credential outside data literals cannot safely be
        # rewritten into Python syntax. Omit the diagnostic rather than leak it
        # or pretend it is replayable execution source.
        if _secret_text(result, secrets) != result:
            return "# [REDACTED] source omitted; exact replay unavailable"
        ast.parse(result)
        return result
    except (SyntaxError, ValueError, RecursionError, tokenize.TokenError):
        return "# [REDACTED] source omitted; exact replay unavailable"


def _redact_assignment(match):
    assigned = match.group(0)[len(match.group(1)) :]
    if assigned.startswith(('"', "'")):
        quote = assigned[0]
        return match.group(1) + quote + _MARK + quote
    return match.group(1) + _MARK


def _serialized_container(value):
    if value.lstrip().startswith(("{", "[")):
        try:
            return json.loads(value)
        except ValueError:
            pass
    return None


def _snapshot_reference_fields(value):
    """Identify structural ID slots, never exempt arbitrary credential strings."""
    fields = set()
    if not isinstance(value, dict):
        return fields
    candidates = [value, value.get("runtime_snapshot")]
    for snapshot in candidates:
        if not (
            isinstance(snapshot, dict)
            and isinstance(snapshot.get("frames"), dict)
            and isinstance(snapshot.get("programs"), dict)
            and isinstance(snapshot.get("data_store"), dict)
            and isinstance(snapshot.get("execution_trace"), list)
        ):
            continue
        identities = set(snapshot["data_store"])

        def reference_map(mapping):
            if isinstance(mapping, dict):
                for key, identity in mapping.items():
                    if isinstance(identity, str) and identity in identities:
                        fields.add((id(mapping), key))

        def structure(node):
            if isinstance(node, dict):
                for key, item in node.items():
                    if key in {
                        "bindings",
                        "input_refs",
                        "output_refs",
                        "partial_output_refs",
                        "result_refs",
                    }:
                        reference_map(item)
                    if key == "partial_outputs" and node.get("kind") == "failed":
                        reference_map(item)
                    if key == "outputs" and node.get("kind") == "completed":
                        reference_map(item)
                    if (
                        key == "value_id"
                        and isinstance(item, str)
                        and item in identities
                    ):
                        fields.add((id(node), key))
                    # Actual operation values and arguments can contain fields
                    # named bindings/token too; they are never structural here.
                    if key not in {
                        "inputs",
                        "outputs",
                        "partial_outputs",
                        "output",
                        "results",
                        "arguments",
                        "value",
                        "env",
                    }:
                        structure(item)
            elif isinstance(node, (list, tuple)):
                for item in node:
                    structure(item)

        for frame in snapshot["frames"].values():
            structure(frame)
        structure(snapshot["execution_trace"])
        structure(snapshot.get("pending_resume_events", {}))
        for entry in snapshot["data_store"].values():
            if isinstance(entry, dict):
                structure(entry.get("provenance", {}))
                structure(entry.get("coverage", []))
                provenance = entry.get("provenance")
                computation = (
                    provenance.get("computation", {})
                    if isinstance(provenance, dict)
                    else {}
                )
                if isinstance(computation, dict):
                    reference_map(computation.get("inputs"))
                evidence = entry.get("value")
                if (
                    isinstance(evidence, dict)
                    and evidence.get("kind") == "descriptive_failure_evidence"
                    and evidence.get("executable") is False
                    and isinstance(evidence.get("program_ref"), str)
                    and isinstance(evidence.get("frame_id"), str)
                    and evidence.get("program_ref") in snapshot["programs"]
                    and evidence.get("frame_id") in snapshot["frames"]
                ):
                    structure(evidence)
    return fields


def _collect_source(source, secrets):
    try:
        tree = ast.parse(source)
    except (ValueError, SyntaxError, RecursionError):
        return

    def literals(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if node.value and node.value != _MARK:
                secrets.add(node.value)
        elif isinstance(node, ast.Subscript):
            literals(node.value)  # The index is a reference, not secret data.
        elif isinstance(node, ast.Dict):
            for value in node.values:
                literals(value)
        elif isinstance(node, ast.Call):
            for i, arg in enumerate(node.args):
                if not (
                    i == 0
                    and (
                        isinstance(node.func, ast.Attribute)
                        and node.func.attr == "get"
                        or isinstance(node.func, ast.Name)
                        and node.func.id == "call"
                    )
                ):
                    literals(arg)
            for keyword in node.keywords:
                literals(keyword.value)
        else:
            for child in ast.iter_child_nodes(node):
                literals(child)

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and _SENSITIVE.match(t.id) for t in node.targets
        ):
            literals(node.value)
        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and _SENSITIVE.match(node.target.id)
        ):
            if node.value is not None:
                literals(node.value)
        elif isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if (
                    isinstance(key, ast.Constant)
                    and isinstance(key.value, str)
                    and _SENSITIVE.match(key.value)
                ):
                    literals(value)
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "plan"
            and node.args
        ):
            if isinstance(node.args[0], ast.Constant) and isinstance(
                node.args[0].value, str
            ):
                _collect_source(node.args[0].value, secrets)


def _source_sequence(owner, key):
    return (
        key == "statements"
        or key == "body"
        and owner.get("kind") == "loop"
        or key == "remaining"
        and owner.get("kind") == "statements"
    )


def _collect(value, secrets, reference_fields=None):
    if reference_fields is None:
        reference_fields = _snapshot_reference_fields(value)
    if isinstance(value, dict):
        for key, item in value.items():
            if (id(value), key) in reference_fields:
                continue
            if key in {"script", "failed_statement"} and isinstance(item, str):
                _collect_source(item, secrets)
            elif key == "source" and "source_sha256" in value and isinstance(item, str):
                _collect_source(item, secrets)
            elif _source_sequence(value, key) and isinstance(item, (list, tuple)):
                for part in item:
                    if isinstance(part, str):
                        _collect_source(part, secrets)
            if (
                _SENSITIVE.match(str(key))
                and str(key).lower() != "headers"
                and isinstance(item, str)
                and len(item) >= 1
                and item != _MARK
            ):
                secrets.add(item)
                if item.lower().startswith("bearer ") and len(item) > 15:
                    secrets.add(item[7:])
            _collect(item, secrets, reference_fields)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _collect(item, secrets, reference_fields)
    elif isinstance(value, str):
        parsed = _serialized_container(value)
        if parsed is not None:
            _collect(parsed, secrets)


def _clean(value, secrets, reference_fields=None):
    if reference_fields is None:
        reference_fields = _snapshot_reference_fields(value)
    if isinstance(value, dict):
        cleaned = {}
        for key, item in value.items():
            if (id(value), key) in reference_fields:
                cleaned[key] = item
            elif _SENSITIVE.match(str(key)):
                cleaned[key] = _MARK
            elif key in {"script", "failed_statement"} and isinstance(item, str):
                cleaned[key] = _python_source(item, secrets)
            elif key == "source" and "source_sha256" in value and isinstance(item, str):
                cleaned[key] = _python_source(item, secrets)
            elif _source_sequence(value, key) and isinstance(item, (list, tuple)):
                cleaned[key] = [
                    (
                        _python_source(part, secrets)
                        if isinstance(part, str)
                        else _clean(part, secrets, reference_fields)
                    )
                    for part in item
                ]
            else:
                cleaned[key] = _clean(item, secrets, reference_fields)
        return cleaned
    if isinstance(value, list):
        return [_clean(item, secrets, reference_fields) for item in value]
    if isinstance(value, tuple):
        return tuple(_clean(item, secrets, reference_fields) for item in value)
    if isinstance(value, str):
        parsed = _serialized_container(value)
        if parsed is not None:
            cleaned = _clean(parsed, secrets)
            return (
                value if cleaned == parsed else json.dumps(cleaned, ensure_ascii=False)
            )
        return _text(value, secrets)
    return value


def redact(value):
    """Return a sanitized diagnostic copy; raw runtime state remains sensitive.

    This is best-effort redaction, not a comprehensive DLP boundary.
    """
    secrets = {
        secret
        for key, secret in os.environ.items()
        if len(secret) >= 12
        and (
            _SENSITIVE.match(key)
            or re.search(r"(?i)(?:api.?key|access.?token|secret|password)", key)
        )
    }
    _collect(value, secrets)
    return _clean(value, sorted(secrets, key=len, reverse=True))


def diagnostic_fidelity(original, cleaned):
    """Exact-copy fidelity of this record, never a claim of task replayability."""
    marked = _MARK in json.dumps(cleaned, ensure_ascii=False, default=str)
    exact_copy = original == cleaned
    limitations = (
        ["data_redacted_or_omitted; diagnostic is not exact execution evidence"]
        if not exact_copy
        else (
            ["existing_redaction_marker; exact execution replay is not attested"]
            if marked
            else []
        )
    )
    return {
        "representation": "redacted_diagnostic",
        "exact_copy": exact_copy,
        "exact_replay": exact_copy and not marked,
        "limitations": limitations,
    }


def diagnostic_record(record, *, private_replay_available=False):
    cleaned = redact(record)
    return {
        **cleaned,
        "_record_evidence": {
            **diagnostic_fidelity(record, cleaned),
            "private_replay_available": private_replay_available,
        },
    }
