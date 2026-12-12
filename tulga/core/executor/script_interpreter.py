"""Restricted, resumable AST interpreter for Plan programs."""

from __future__ import annotations

import ast
import json
import hashlib
from dataclasses import dataclass, replace
from collections.abc import Mapping
from typing import Any

from tulga.core.information_manager.paths import path_error
from tulga.core.information_manager import (
    InformationView,
    normalize_sources,
    normalize_coverage,
    project_coverage,
    reference_expression,
    unknown_metadata,
)

from tulga.contracts.events import ChildCompleted, ChildFailed
from tulga.contracts.validation import (
    validate_collection,
    CollectionLimitError,
    DEFAULT_MAX_COLLECTION,
)
from tulga.contracts.transitions import (
    Complete,
    Continue,
    Fail,
    InformationUpdate,
    Spawn,
    Transition,
)
from tulga.contracts.frames import ExecutionError, PlanState
from tulga.contracts.programs import Goal, OutputContract, Plan
from tulga.contracts.values import FrozenMap, thaw, as_dict
from .execution_partition import ScriptValidationError


@dataclass(frozen=True)
class _Invocation:
    program: Call | Goal | Plan
    target: str | None = None
    input_refs: FrozenMap = FrozenMap()


from tulga.contracts.programs import Call


class _NativeEnvironment(dict):
    """Per-advance detached locals and diagnostics, never persistent state."""


class ScriptInterpreter:
    """Interpret a bounded Python-like subset without ``eval`` or ``exec``."""

    DEFAULT_LIMITS = FrozenMap(
        {
            "max_steps": 1000,
            "max_iterations": 100,
            "max_ast_nodes": 500,
            "max_nesting": 32,
            "max_collection": DEFAULT_MAX_COLLECTION,
        }
    )

    def __init__(
        self,
        *,
        max_steps: int = DEFAULT_LIMITS["max_steps"],
        max_iterations: int = DEFAULT_LIMITS["max_iterations"],
        max_ast_nodes: int = DEFAULT_LIMITS["max_ast_nodes"],
        max_nesting: int = DEFAULT_LIMITS["max_nesting"],
        max_collection: int = DEFAULT_LIMITS["max_collection"],
        native_python=None,
    ) -> None:
        for name, value in {
            "max_steps": max_steps,
            "max_iterations": max_iterations,
            "max_ast_nodes": max_ast_nodes,
            "max_nesting": max_nesting,
            "max_collection": max_collection,
        }.items():
            if type(value) is not int or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        self.max_steps = max_steps
        self.max_iterations = max_iterations
        self.max_ast_nodes = max_ast_nodes
        self.max_nesting = max_nesting
        self.max_collection = max_collection
        self.native_python = native_python

    def advance(self, frame, state, resume_event, information):
        computations = []
        transition = self._advance(
            frame, state, resume_event, information, computations
        )
        if computations:
            transition = replace(
                transition,
                decision=FrozenMap(
                    {
                        "kind": "native_expression_execution",
                        "computations": computations,
                        "transition": (
                            thaw(transition.decision) if transition.decision else None
                        ),
                    }
                ),
            )
        return transition

    def _advance(self, frame, state, resume_event, information, computations):
        plan = frame.program
        if not isinstance(plan, Plan):
            raise TypeError("ScriptInterpreter requires a Plan program")
        env = {}
        stack = []
        current_statement = None
        previous = information.bound_values.to_dict()
        transfers = {}
        aliases = {}
        metadata = {
            name: descriptor.to_dict()
            for name, descriptor in information.values.items()
        }
        previous_metadata = dict(metadata)
        try:
            if (
                state.control_stack
                and state.control_stack[0].get("native_region")
                and self.native_python is None
            ):
                raise ScriptValidationError(
                    "restoring a native region requires the same trusted-offline backend"
                )
            tree = self.validate(plan.script)
            # Existing managed tuple intermediates must not acquire new JSON
            # commit boundaries (which would turn tuples into lists). Retain
            # managed statement execution conservatively for such programs.
            native_regions = self.native_python is not None and not any(
                isinstance(node, ast.Tuple) for node in ast.walk(tree)
            )
            env, stack = self._restore_state(plan, state, information)
            if self.native_python is not None:
                env = _NativeEnvironment(env)
                env.metadata = metadata
                env.computations = computations
                from .execution_partition import BUILTINS, PRIMITIVES, LEGACY_HELPERS

                if set(env) & (set(BUILTINS) | PRIMITIVES | LEGACY_HELPERS):
                    raise ScriptValidationError(
                        "hybrid bindings cannot shadow builtin or managed function names"
                    )
            if resume_event is not None:
                if isinstance(resume_event, ChildFailed):
                    return Transition(
                        state,
                        Fail(
                            resume_event.error,
                            {
                                "__failure_evidence": self._failure_evidence(
                                    frame,
                                    state,
                                    resume_event.error,
                                    resume_event.child_id,
                                    resume_event.failure_evidence,
                                )
                            },
                            recovery_bindings=plan.recovery_bindings,
                        ),
                    )
                if not isinstance(resume_event, ChildCompleted):
                    raise ScriptValidationError(
                        "Plan received an incompatible resume event"
                    )
                if not state.pending_assignment:
                    raise ScriptValidationError(
                        "child result has no pending continuation"
                    )
                value = self._child_value(resume_event)
                target = state.pending_assignment
                child_metadata = self._child_metadata(resume_event)
                if target == "__return__":
                    return self._complete(plan, value, state, metadata=child_metadata)
                if target != "__discard__":
                    validate_collection(
                        value, self.max_collection, location=f"binding {target}"
                    )
                    env[target] = thaw(value)
                    metadata[target] = child_metadata
                    if (
                        set(resume_event.outputs) == {"result"}
                        and "result" in resume_event.output_types
                    ):
                        transfers[target] = (
                            env[target],
                            {
                                "child_id": resume_event.child_id,
                                "output": "result",
                            },
                        )
                        metadata[target]["value_id"] = resume_event.output_refs.get(
                            "result"
                        )

            for _ in range(self.max_steps):
                if not stack:
                    raise ScriptValidationError("script ended without return")
                top = stack[-1]
                if top["kind"] == "loop":
                    items = (
                        env[top["collection"]] if "collection" in top else top["items"]
                    )
                    if top["index"] >= len(items):
                        stack.pop()
                        continue
                    env[top["target"]] = items[top["index"]]
                    origin = metadata.get(top.get("collection"), {})
                    metadata[top["target"]] = {
                        "coverage": project_coverage(
                            origin.get("coverage", ()), [top["index"]]
                        ),
                        "provenance": (
                            {
                                "sources": [
                                    {
                                        "value_id": origin["value_id"],
                                        "path": [top["index"]],
                                    }
                                ]
                            }
                            if origin.get("value_id")
                            else origin.get("provenance", {})
                        ),
                    }
                    top["index"] += 1
                    stack.append({"kind": "block", "statements": top["body"], "pc": 0})
                    continue
                statements = top["statements"]
                if top["pc"] >= len(statements):
                    stack.pop()
                    continue
                if native_regions:
                    from .execution_partition import region_at

                    region = region_at(statements, top["pc"])
                    if region is not None:
                        pending_updates = self._updates(
                            env,
                            previous,
                            transfers,
                            aliases,
                            metadata,
                            previous_metadata,
                        )
                        if pending_updates:
                            # Publish preceding managed assignments first so every
                            # native input has an authoritative identity.
                            return Transition(
                                self._state(stack), Continue(), pending_updates
                            )
                        return self._native_region(
                            frame, state, information, stack, region
                        )
                statement = ast.parse(statements[top["pc"]], mode="exec").body[0]
                current_statement = statements[top["pc"]]
                if isinstance(statement, ast.AugAssign):
                    # Hybrid admission permits AugAssign even when tuple
                    # compatibility keeps statement execution managed. Reuse
                    # value assignment, never Python in-place alias mutation.
                    statement = ast.copy_location(
                        ast.Assign(
                            [statement.target],
                            ast.BinOp(
                                ast.Name(statement.target.id, ast.Load()),
                                statement.op,
                                statement.value,
                            ),
                        ),
                        statement,
                    )
                if isinstance(env, _NativeEnvironment):
                    env.expression_metadata = {}
                top["pc"] += 1
                expression_metadata = (
                    self._metadata(statement.value, env, metadata)
                    if isinstance(statement, (ast.Assign, ast.Return))
                    else {}
                )
                loop_metadata = (
                    self._metadata(statement.iter, env, metadata)
                    if isinstance(statement, ast.For)
                    else None
                )
                result = self._execute_statement(statement, env, stack, aliases)
                if isinstance(statement, (ast.Assign, ast.Return)):
                    expression_metadata = self._computed_metadata(
                        statement.value, env, expression_metadata
                    )
                if loop_metadata is not None:
                    loop_metadata = self._computed_metadata(
                        statement.iter, env, loop_metadata
                    )
                if isinstance(statement, ast.Assign) and not isinstance(
                    result, _Invocation
                ):
                    metadata[statement.targets[0].id] = expression_metadata
                if loop_metadata is not None:
                    if isinstance(statement.iter, ast.Name) and metadata.get(
                        statement.iter.id, {}
                    ).get("value_id"):
                        loop_metadata["value_id"] = metadata[statement.iter.id][
                            "value_id"
                        ]
                    metadata[stack[-1]["collection"]] = loop_metadata
                if isinstance(result, _Invocation):
                    next_state = self._state(stack, pending=result.target)
                    child_inputs = (
                        result.program.arguments
                        if isinstance(result.program, Call)
                        else result.program.inputs
                    )
                    for name, value in child_inputs.items():
                        validate_collection(
                            value, self.max_collection, location=f"child input {name}"
                        )
                    return Transition(
                        next_state,
                        Spawn(
                            result.program,
                            child_inputs,
                            result.input_refs,
                            self._call_metadata(
                                statement.value, env, metadata, result.program
                            ),
                        ),
                        self._updates(
                            env,
                            previous,
                            transfers,
                            aliases,
                            metadata,
                            previous_metadata,
                        ),
                    )
                if isinstance(result, Complete):
                    return self._complete(
                        plan,
                        result.outputs.get("result"),
                        self._state(stack),
                        self._updates(
                            env,
                            previous,
                            transfers,
                            aliases,
                            metadata,
                            previous_metadata,
                        ),
                        expression_metadata,
                    )
            state = self._state(stack)
            error = ExecutionError(
                "script_budget_exhausted",
                "script step budget exhausted",
                effect_status="none",
            )
        except (
            SyntaxError,
            ValueError,
            TypeError,
            KeyError,
            ArithmeticError,
        ) as exc:
            error = getattr(exc, "execution_error", None) or ExecutionError(
                (
                    "collection_limit_exceeded"
                    if isinstance(exc, CollectionLimitError)
                    else "script_error"
                ),
                str(exc) or type(exc).__name__,
                effect_status="none",
            )
            if stack:
                state = self._state(
                    stack,
                    pending=(
                        state.pending_assignment if current_statement is None else None
                    ),
                )
        recovery = {name: env[name] for name in plan.recovery_bindings if name in env}
        updates = self._updates(
            recovery, previous, transfers, aliases, metadata, previous_metadata
        )
        return Transition(
            state,
            Fail(
                error,
                {
                    "__failure_evidence": self._failure_evidence(
                        frame, state, error, failed_statement=current_statement
                    )
                },
                recovery_bindings=plan.recovery_bindings,
            ),
            updates,
        )

    def _native_region(self, frame, state, information, stack, region):
        """Prepare/commit one pure region at ordinary Controller step boundaries."""
        identity = hashlib.sha256(region.source.encode()).hexdigest()
        refs = {name: information.refs.get(name) for name in region.inputs}
        marker = {
            "source": region.source,
            "source_sha256": identity,
            "inputs": refs,
            "outputs": list(region.outputs),
            "length": region.length,
        }
        pending = (
            state.control_stack[0].get("native_region") if state.control_stack else None
        )
        if pending is None:
            return Transition(
                self._state(stack, native_region=marker),
                Continue(),
                decision=FrozenMap({"kind": "native_prepared", **marker}),
            )
        if thaw(pending) != marker:
            error = ExecutionError(
                "native_input_version_changed",
                "native source, input identities or boundary changed after preparation",
                effect_status="none",
            )
            return self._native_failure(frame, state, error, region.source)
        descriptors = {
            name: {**thaw(information.values.get(name, {})), "value_id": refs[name]}
            for name in region.inputs
            if refs[name] is not None
        }
        result = self.native_python.execute(
            region.source,
            {
                name: thaw(information.bound_values[name])
                for name in region.inputs
                if refs[name] is not None
            },
            {name: "json" for name in region.outputs},
            descriptors,
            max_collection=self.max_collection,
        )
        if isinstance(result, Fail):
            return self._native_failure(frame, state, result.error, region.source)
        # The controller is single-owner: no frame bindings can change between
        # these reads and this transition's atomic namespace replacement.
        updates = tuple(
            InformationUpdate(
                name, {"value": thaw(value), **thaw(result.output_metadata[name])}
            )
            for name, value in result.outputs.items()
        )
        stack[-1]["pc"] += region.length
        return Transition(
            self._state(stack),
            Continue(),
            updates,
            FrozenMap(
                {
                    "kind": "native_committed",
                    "source_sha256": identity,
                    "inputs": refs,
                    "outputs": list(result.outputs),
                }
            ),
        )

    def _native_failure(self, frame, state, error, source):
        evidence = self._failure_evidence(frame, state, error, failed_statement=source)
        evidence["failed_region"] = {
            "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
            "committed_bindings": dict(frame.frame.bindings),
            "access": "inspectable evidence; executable recovery outputs remain explicit",
        }
        return Transition(
            state,
            Fail(
                error,
                {"__failure_evidence": evidence},
                recovery_bindings=frame.program.recovery_bindings,
            ),
            decision=FrozenMap({"kind": "native_failed", "error": as_dict(error)}),
        )

    @staticmethod
    def _failure_evidence(
        frame, state, error, child_id=None, child_evidence=None, failed_statement=None
    ):
        """Describe a failed attempt; this record is never an executable checkpoint."""
        runtime = state.control_stack[0].to_dict() if state.control_stack else {}
        blocks = []
        for block in runtime.get("stack", []):
            if block["kind"] == "block":
                pc = block["pc"]
                if failed_statement is None and state.pending_assignment and pc:
                    failed_statement = block["statements"][pc - 1]
                blocks.append(
                    {"kind": "statements", "remaining": list(block["statements"][pc:])}
                )
            elif block["kind"] == "loop":
                blocks.append(
                    {
                        "kind": "loop",
                        "next_index": block["index"],
                        "collection_binding": block.get("collection"),
                        "body_description": list(block["body"]),
                    }
                )
        completed = [
            {
                "trace_ref": item["id"],
                "operation": item["operation"],
                "output_refs": item.get("output_refs", {}),
                "effects": item.get("effects", ()),
            }
            for item in frame.frame.execution_records
            if item.get("status") == "succeeded"
        ]
        return {
            "kind": "descriptive_failure_evidence",
            "executable": False,
            "frame_id": frame.frame.id,
            "program_ref": frame.frame.program_id,
            "failure": as_dict(error),
            "failed_child": child_id,
            "failed_child_evidence": (
                as_dict(child_evidence) if child_evidence else None
            ),
            "completed": completed,
            "remaining_work": {"failed_statement": failed_statement, "blocks": blocks},
            "verification_required_before_retry": error.effect_status
            not in {"none", "confirmed"},
            "retry_disposition": {
                "none": "repair_then_select_new_work",
                "confirmed": "do_not_repeat_confirmed_effect",
            }.get(error.effect_status, "verify_before_retry"),
        }

    def _restore_state(self, plan: Plan, state: PlanState, information):
        env = {**plan.inputs.to_dict(), **information.bound_values.to_dict()}
        if not state.control_stack:
            statements = tuple(
                ast.unparse(node) for node in ast.parse(plan.script).body
            )
            return env, [{"kind": "block", "statements": statements, "pc": 0}]
        runtime = state.control_stack[0].to_dict()
        return {**runtime.get("env", {}), **env}, runtime.get("stack", [])

    @staticmethod
    def _state(stack, pending=None, native_region=None):
        main_pc = stack[0].get("pc", 0) if stack else 0
        runtime = FrozenMap(
            {
                "stack": stack,
                **({"native_region": native_region} if native_region else {}),
            }
        )
        return PlanState(
            program_counter=main_pc,
            control_stack=(runtime,),
            pending_assignment=pending,
        )

    def _updates(
        self, env, previous, transfers, aliases, metadata=None, previous_metadata=None
    ):
        updates = []
        available = dict(previous)
        ordered, visiting = [], set()

        def order(name):
            if name in visiting:
                return
            visiting.add(name)
            source = aliases.get(name)
            if source in env and env[source] is env[name]:
                order(source)
            ordered.append(name)

        for name in env:
            order(name)
        for name in ordered:
            value = env[name]
            if name in transfers and value is transfers[name][0]:
                validate_collection(
                    value, self.max_collection, location=f"binding {name}"
                )
                updates.append(InformationUpdate(name, transfers[name][1]))
            else:
                source = aliases.get(name)
                alias = (
                    source in available
                    and (source not in env or env[source] is value)
                    and type(available[source]) is type(value)
                    and available[source] == value
                )
                metadata_changed = previous_metadata is not None and any(
                    (metadata or {}).get(name, {}).get(key)
                    != previous_metadata.get(name, {}).get(key)
                    for key in ("coverage", "provenance")
                )
                if (
                    name in previous
                    and type(previous[name]) is type(value)
                    and previous[name] == value
                    and not alias
                    and not metadata_changed
                ):
                    available[name] = value
                    continue
                validate_collection(
                    value, self.max_collection, location=f"binding {name}"
                )
                spec = (
                    {"alias": source}
                    if alias
                    else {"value": value, **(metadata or {}).get(name, {})}
                )
                updates.append(InformationUpdate(name, spec))
            available[name] = value
        return tuple(updates)

    @staticmethod
    def _child_value(event: ChildCompleted):
        if set(event.outputs) == {"result"}:
            return event.outputs["result"]
        return event.outputs.to_dict()

    @staticmethod
    def _child_metadata(event):
        descriptors = {
            name: {
                **thaw(event.output_metadata.get(name, {})),
                "value_id": event.output_refs.get(name),
            }
            for name in event.outputs
        }
        view = InformationView(descriptors, event.outputs, event.output_refs)
        expression = (
            reference_expression("result")
            if set(event.outputs) == {"result"}
            else {name: reference_expression(name) for name in event.outputs}
        )
        return view.metadata(expression)

    def _complete(self, plan, value, state, updates=(), metadata=None):
        value = thaw(value)
        validate_collection(value, self.max_collection, location="Plan result")
        if plan.output_contract.output_type.lower() not in {"json", "any"}:
            from tulga.contracts.validation import validate_value

            validate_value(plan.output_contract.output_type, value)
        return Transition(
            state,
            Complete(
                {"result": value},
                {"result": plan.output_contract.output_type},
                output_metadata={"result": metadata or unknown_metadata({})},
            ),
            updates,
        )

    @staticmethod
    def _with_computations(metadata, produced):
        """Retain executed computation evidence, without inferring lineage."""
        facts = []
        for item in (metadata, *produced):
            provenance = thaw(item.get("provenance", {}))
            for fact in (
                [provenance["computation"]] if "computation" in provenance else []
            ) + list(provenance.get("computations", ())):
                if fact not in facts:
                    facts.append(fact)
        if not facts:
            return metadata
        provenance = {
            key: value
            for key, value in thaw(metadata.get("provenance", {})).items()
            if key not in {"computation", "computations"}
        }
        provenance["computation" if len(facts) == 1 else "computations"] = (
            facts[0] if len(facts) == 1 else facts
        )
        return {**metadata, "provenance": provenance}

    def _computed_metadata(self, node, env, fallback):
        # Keys are actual AST nodes evaluated in this statement. In particular,
        # unexecuted short-circuit branches cannot fabricate computation evidence.
        cache = getattr(env, "expression_metadata", {})
        if node in cache:
            return cache[node]
        return self._with_computations(
            fallback,
            (
                [cache[part] for part in ast.walk(node) if part in cache]
                if node is not None
                else []
            ),
        )

    def _metadata(self, node, env, metadata):
        if self.native_python is not None:
            from .execution_partition import needs_native

            if needs_native(node):
                # Metadata must never run native computation or skipped branches.
                return self._computed_metadata(
                    node,
                    env,
                    unknown_metadata(
                        {
                            part.id: metadata[part.id]
                            for part in ast.walk(node)
                            if isinstance(part, ast.Name) and part.id in metadata
                        }
                    ),
                )
        try:
            return self._derive_metadata(node, env, metadata)
        except (
            ValueError,
            TypeError,
            KeyError,
            ArithmeticError,
        ):
            # Metadata inspection must not evaluate an otherwise skipped branch.
            dependencies = {
                part.id: metadata[part.id]
                for part in ast.walk(node)
                if isinstance(part, ast.Name) and part.id in metadata
            }
            return unknown_metadata(dependencies)

    def _derive_metadata(self, node, env, metadata):
        """Track declared value dependencies, not arbitrary program lineage."""

        def reference(part):
            if isinstance(part, ast.Name):
                return part.id, []
            if isinstance(part, (ast.Subscript, ast.Attribute)):
                base = reference(part.value)
                if base:
                    key = (
                        part.attr
                        if isinstance(part, ast.Attribute)
                        else self._expression(part.slice, env)
                    )
                    return base[0], [*base[1], key]

        selected = reference(node)
        if selected and selected[0] in env:
            name = selected[0]
            descriptor = metadata.get(name, {})
            view = InformationView(
                {name: descriptor},
                {name: env[name]},
                {name: descriptor["value_id"]} if descriptor.get("value_id") else {},
            )
            try:
                return self._with_computations(
                    view.metadata(reference_expression(*selected)), [descriptor]
                )
            except (ValueError, TypeError, KeyError):
                # The evaluator owns value-access diagnostics; metadata must
                # not replace the executable expression's error semantics.
                return unknown_metadata({selected[0]: metadata.get(selected[0], {})})
        if isinstance(node, ast.Constant):
            return {
                "coverage": [{"path": [], "status": "not_applicable", "scope": None}]
            }
        if isinstance(node, (ast.Dict, ast.List, ast.Tuple)):
            children = (
                [
                    (self._expression(key, env), value)
                    for key, value in zip(node.keys, node.values)
                ]
                if isinstance(node, ast.Dict)
                else list(enumerate(node.elts))
            )
            annotations, sources = [], []
            for key, value in children:
                child = self._metadata(value, env, metadata)
                annotations.extend(
                    {**item, "path": [key, *item["path"]]}
                    for item in child.get("coverage", ())
                )
                sources.extend(child.get("provenance", {}).get("sources", []))
            return {
                "coverage": normalize_coverage(annotations),
                "provenance": {"sources": normalize_sources(sources)},
            }
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id == "append" and len(node.args) == 2:
                # Existing element annotations already identify their sources.
                # Resolving the whole accumulator via InformationView.metadata
                # would add its complete source/version history to every path
                # on each append, creating spurious quadratic dependency fan-out.
                left_reference = reference(node.args[0])
                if left_reference and left_reference[0] in metadata:
                    descriptor = metadata[left_reference[0]]
                    sources = list(descriptor.get("provenance", {}).get("sources", ()))
                    if descriptor.get("value_id") is not None:
                        sources.append(
                            {
                                "value_id": descriptor["value_id"],
                                "path": left_reference[1],
                            }
                        )
                    left = {
                        "coverage": project_coverage(
                            descriptor.get("coverage", ()), left_reference[1]
                        ),
                        "provenance": {"sources": normalize_sources(sources)},
                    }
                else:
                    left = self._metadata(node.args[0], env, metadata)
                right = self._metadata(node.args[1], env, metadata)
                index = len(self._expression(node.args[0], env))
                return {
                    "coverage": normalize_coverage(
                        [
                            *left.get("coverage", []),
                            *[
                                {**item, "path": [index, *item["path"]]}
                                for item in right.get("coverage", [])
                            ],
                        ]
                    ),
                    "provenance": {
                        "sources": normalize_sources(
                            [
                                *left.get("provenance", {}).get("sources", []),
                                *right.get("provenance", {}).get("sources", []),
                            ]
                        )
                    },
                }
            if node.func.id == "json_encode":
                child = self._metadata(node.args[0], env, metadata)
                return {
                    **child,
                    "coverage": normalize_coverage(
                        [{**item, "path": []} for item in child.get("coverage", [])]
                    ),
                }
        dependencies = {
            str(index): self._metadata(child, env, metadata)
            for index, child in enumerate(ast.iter_child_nodes(node))
            if isinstance(child, ast.expr)
        }
        return unknown_metadata(dependencies)

    def _call_metadata(self, node, env, metadata, program):
        if isinstance(program, Call):
            return {
                keyword.arg: self._metadata(keyword.value, env, metadata)
                for keyword in node.keywords
            }
        inputs = next(
            (keyword.value for keyword in node.keywords if keyword.arg == "inputs"),
            None,
        )
        if isinstance(inputs, ast.Dict):
            return {
                self._expression(key, env): self._metadata(value, env, metadata)
                for key, value in zip(inputs.keys, inputs.values)
            }
        whole = self._metadata(inputs, env, metadata) if inputs is not None else {}
        return {
            key: {
                "coverage": project_coverage(whole.get("coverage", ()), [key]),
                "provenance": whole.get("provenance", {}),
            }
            for key in program.inputs
        }

    def _execute_statement(self, node, env, stack, aliases):
        if isinstance(node, ast.Assign):
            if len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name):
                raise ScriptValidationError("only single-name assignment is supported")
            value = self._expression(node.value, env)
            if isinstance(value, _Invocation):
                value = replace(value, target=node.targets[0].id)
            else:
                validate_collection(
                    value, self.max_collection, location=f"binding {node.targets[0].id}"
                )
                env[node.targets[0].id] = value
                if (
                    isinstance(node.value, ast.Name)
                    and node.value.id != node.targets[0].id
                ):
                    aliases[node.targets[0].id] = node.value.id
            return value
        if isinstance(node, ast.Expr):
            from .execution_partition import MUTATING

            call = node.value
            if (
                self.native_python is not None
                and isinstance(call, ast.Call)
                and isinstance(call.func, ast.Attribute)
                and call.func.attr in MUTATING
            ):
                # Tuple-compatible managed fallback still executes an admitted
                # mutation as the same value-producing native computation.
                name = call.func.value.id
                source = ast.unparse(node) + "\nnative_result = " + name
                env[name] = self._native_value(call, source, env)
                env.metadata[name] = env.expression_metadata[call]
                aliases.pop(name, None)
                return None
            value = self._expression(node.value, env)
            if isinstance(value, _Invocation):
                value = replace(value, target="__discard__")
            return value
        if isinstance(node, ast.Return):
            value = None if node.value is None else self._expression(node.value, env)
            if isinstance(value, _Invocation):
                value = replace(value, target="__return__")
                return value
            return Complete({"result": value})
        if isinstance(node, ast.If):
            branch = node.body if self._expression(node.test, env) else node.orelse
            if branch:
                stack.append(
                    {
                        "kind": "block",
                        "statements": tuple(ast.unparse(x) for x in branch),
                        "pc": 0,
                    }
                )
            return None
        if isinstance(node, ast.For):
            if not isinstance(node.target, ast.Name):
                raise ScriptValidationError("for target must be a name")
            items = self._expression(node.iter, env)
            if not isinstance(items, (list, tuple)) or len(items) > self.max_collection:
                raise ScriptValidationError("for collection is not a bounded list")
            if len(items) > self.max_iterations:
                raise ScriptValidationError("for iteration limit exceeded")
            collection = f"$loop:{len(stack)}"
            env[collection] = items
            if isinstance(node.iter, ast.Name) and node.iter.id != collection:
                aliases[collection] = node.iter.id
            stack.append(
                {
                    "kind": "loop",
                    "target": node.target.id,
                    "collection": collection,
                    "index": 0,
                    "body": tuple(ast.unparse(x) for x in node.body),
                }
            )
            return None
        if isinstance(node, ast.Pass):
            return None
        raise ScriptValidationError(f"unsupported statement: {type(node).__name__}")

    def _expression(self, node, env):
        if self.native_python is not None:
            from .execution_partition import (
                needs_native,
                dependencies,
                PRIMITIVES,
                LEGACY_HELPERS,
            )

            managed = any(
                isinstance(part, ast.Call)
                and isinstance(part.func, ast.Name)
                and part.func.id in PRIMITIVES | LEGACY_HELPERS
                for part in ast.walk(node)
            )
            if (
                not managed
                and not isinstance(node, (ast.BoolOp, ast.Compare))
                and needs_native(node)
            ):
                source = "native_result = " + ast.unparse(node)
                return self._native_value(node, source, env)
        return self._managed_expression(node, env)

    def _native_value(self, node, source, env):
        from .execution_partition import dependencies

        names, _ = dependencies(ast.parse(source))
        descriptors = {
            n: env.metadata[n] for n in names if n in getattr(env, "metadata", {})
        }
        outcome = self.native_python.execute(
            source,
            {n: env[n] for n in names if n in env},
            {"native_result": "json"},
            descriptors,
            max_collection=self.max_collection,
        )
        if hasattr(env, "computations"):
            env.computations.append(
                {
                    "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
                    "source": source,
                    "inputs": {n: descriptors[n].get("value_id") for n in descriptors},
                    "outcome": "failed" if isinstance(outcome, Fail) else "succeeded",
                    "metadata": (
                        {}
                        if isinstance(outcome, Fail)
                        else thaw(outcome.output_metadata["native_result"])
                    ),
                }
            )
        if isinstance(outcome, Fail):
            error = ScriptValidationError(outcome.error.message)
            error.execution_error = outcome.error
            raise error
        if isinstance(env, _NativeEnvironment):
            if not hasattr(env, "expression_metadata"):
                env.expression_metadata = {}
            env.expression_metadata[node] = thaw(
                outcome.output_metadata["native_result"]
            )
        return thaw(outcome.outputs["native_result"])

    def _managed_expression(self, node, env):
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (str, int, float, bool)) or node.value is None:
                return node.value
            raise ScriptValidationError("unsupported literal")
        if isinstance(node, ast.Name):
            if node.id not in env:
                raise ScriptValidationError(f"unknown variable: {node.id}")
            return env[node.id]
        if isinstance(node, ast.List):
            return [self._plain(self._expression(x, env)) for x in node.elts]
        if isinstance(node, ast.Tuple):
            return tuple(self._plain(self._expression(x, env)) for x in node.elts)
        if isinstance(node, ast.Dict):
            result = {}
            for key, value in zip(node.keys, node.values):
                if key is None:
                    raise ScriptValidationError("dictionary unpacking is prohibited")
                k = self._expression(key, env)
                if not isinstance(k, str):
                    raise ScriptValidationError("dictionary keys must be strings")
                result[k] = self._plain(self._expression(value, env))
            return result
        if isinstance(node, ast.Subscript):
            value = self._expression(node.value, env)
            key = self._expression(node.slice, env)
            if not isinstance(value, (Mapping, list, tuple)):
                raise ScriptValidationError(
                    "indexing is restricted to values and collections"
                )
            try:
                return value[key]
            except (KeyError, IndexError, TypeError) as exc:
                raise self._path_failure(node, value) from exc
        if isinstance(node, ast.Attribute):
            value = self._expression(node.value, env)
            if not isinstance(value, Mapping) or node.attr.startswith("_"):
                raise ScriptValidationError("field access is restricted to mappings")
            try:
                return value[node.attr]
            except KeyError as exc:
                raise self._path_failure(node, value) from exc
        if isinstance(node, ast.BoolOp):
            for expression in node.values:
                value = self._plain(self._expression(expression, env))
                if (
                    isinstance(node.op, ast.And)
                    and not value
                    or isinstance(node.op, ast.Or)
                    and value
                ):
                    return value
            return value
        if isinstance(node, ast.UnaryOp) and isinstance(
            node.op, (ast.Not, ast.USub, ast.UAdd)
        ):
            value = self._expression(node.operand, env)
            return (
                not value
                if isinstance(node.op, ast.Not)
                else (-value if isinstance(node.op, ast.USub) else +value)
            )
        if isinstance(node, ast.Compare):
            left = self._expression(node.left, env)
            for op, comparator in zip(node.ops, node.comparators):
                right = self._expression(comparator, env)
                if not self._compare(op, left, right):
                    return False
                left = right
            return True
        if isinstance(node, ast.BinOp) and isinstance(
            node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod)
        ):
            left, right = self._expression(node.left, env), self._expression(
                node.right, env
            )
            return {
                ast.Add: lambda: left + right,
                ast.Sub: lambda: left - right,
                ast.Mult: lambda: left * right,
                ast.Div: lambda: left / right,
                ast.Mod: lambda: left % right,
            }[type(node.op)]()
        if isinstance(node, ast.Call):
            return self._invocation(node, env)
        raise ScriptValidationError(f"unsupported expression: {type(node).__name__}")

    def _invocation(self, node, env):
        if not isinstance(node.func, ast.Name):
            raise ScriptValidationError(
                "only registered script functions may be called"
            )
        name = node.func.id
        if name in {"concat_text", "replace_text"}:
            return self._text_expression(name, node, env)
        if name == "json_encode":
            if len(node.args) != 1 or node.keywords:
                raise ScriptValidationError("json_encode requires one positional value")
            return json.dumps(
                self._plain(self._expression(node.args[0], env)),
                ensure_ascii=False,
                allow_nan=False,
            )
        if name == "append":
            if len(node.args) != 2 or node.keywords:
                raise ScriptValidationError(
                    "append(list, value) requires two positional arguments"
                )
            values = self._expression(node.args[0], env)
            if not isinstance(values, list) or len(values) >= self.max_collection:
                raise ScriptValidationError("append requires a bounded list")
            return [*values, self._plain(self._expression(node.args[1], env))]
        if name not in {"call", "goal", "plan"}:
            raise ScriptValidationError(f"unsupported function: {name}")
        if (
            not node.args
            or not isinstance(node.args[0], ast.Constant)
            or not isinstance(node.args[0].value, str)
        ):
            raise ScriptValidationError(
                f"{name} requires a literal description or operation"
            )
        first = node.args[0].value
        keyword_values = {
            kw.arg: self._plain(self._expression(kw.value, env))
            for kw in node.keywords
            if kw.arg
        }
        if len(keyword_values) != len(node.keywords):
            raise ScriptValidationError("keyword unpacking is prohibited")
        if name == "call":
            refs = {
                kw.arg: kw.value.id
                for kw in node.keywords
                if isinstance(kw.value, ast.Name)
            }
            return _Invocation(Call(first, keyword_values), input_refs=FrozenMap(refs))
        inputs = keyword_values.pop("inputs", {})
        output_type = keyword_values.pop("output_type", "json")
        if (
            keyword_values
            or not isinstance(inputs, Mapping)
            or not isinstance(output_type, str)
        ):
            raise ScriptValidationError(f"invalid {name} arguments")
        contract = OutputContract(output_type)
        input_node = next(
            (kw.value for kw in node.keywords if kw.arg == "inputs"), None
        )
        refs = {}
        if isinstance(input_node, ast.Dict):
            refs = {
                key.value: value.id
                for key, value in zip(input_node.keys, input_node.values)
                if isinstance(key, ast.Constant) and isinstance(value, ast.Name)
            }
        return _Invocation(
            (
                Goal(first, inputs, contract)
                if name == "goal"
                else Plan(first, inputs, contract)
            ),
            input_refs=FrozenMap(refs),
        )

    @staticmethod
    def _path_failure(node, value):
        index = -1
        while isinstance(node, (ast.Subscript, ast.Attribute)):
            index += 1
            node = node.value
        owner = f"binding {node.id}" if isinstance(node, ast.Name) else "expression"
        return ScriptValidationError(f"{owner}: {path_error(value, index)}")

    def _text_expression(self, name, node, env):
        expected = 3 if name == "replace_text" else None
        if (
            node.keywords
            or not node.args
            or (expected is not None and len(node.args) != expected)
        ):
            raise ScriptValidationError(f"invalid {name} arguments")
        parts = [self._expression(arg, env) for arg in node.args]
        limit = 32_000
        if any(not isinstance(part, str) or len(part) > limit for part in parts):
            raise ScriptValidationError(f"{name} requires bounded strings")
        if name == "replace_text":
            source, old, new = parts
            if not old:
                raise ScriptValidationError(
                    "replace_text requires nonempty search text"
                )
            size = len(source) + source.count(old) * (len(new) - len(old))
        else:
            size = sum(map(len, parts))
        if size > limit:
            raise ScriptValidationError(f"{name} result exceeds text limit")
        return source.replace(old, new) if name == "replace_text" else "".join(parts)

    @staticmethod
    def _plain(value):
        if isinstance(value, _Invocation):
            raise ScriptValidationError(
                "program invocation must be a complete expression"
            )
        return value

    @staticmethod
    def _compare(op, left, right):
        if isinstance(op, ast.Eq):
            return left == right
        if isinstance(op, ast.NotEq):
            return left != right
        if isinstance(op, ast.Lt):
            return left < right
        if isinstance(op, ast.LtE):
            return left <= right
        if isinstance(op, ast.Gt):
            return left > right
        if isinstance(op, ast.GtE):
            return left >= right
        if isinstance(op, ast.In):
            return left in right
        if isinstance(op, ast.NotIn):
            return left not in right
        raise ScriptValidationError("unsupported comparison")

    def validate(self, script):
        """Check executable admission using the same rules as every resume."""
        try:
            tree = ast.parse(script, mode="exec")
        except (SyntaxError, RecursionError) as exc:
            raise ScriptValidationError(
                f"script syntax or nesting rejected: {exc}"
            ) from exc
        if self.native_python is None:
            self._validate(tree)
        else:
            from .execution_partition import validate_hybrid

            if (
                len(list(ast.walk(tree))) > self.max_ast_nodes
                or self._tree_depth(tree) > self.max_nesting
            ):
                raise ScriptValidationError("hybrid AST size or nesting limit exceeded")
            validate_hybrid(tree, self._validate)
        return tree

    def _validate(self, tree):
        nodes = list(ast.walk(tree))
        if len(nodes) > self.max_ast_nodes:
            raise ScriptValidationError(
                f"AST size limit exceeded: {len(nodes)} nodes, limit {self.max_ast_nodes}"
            )
        allowed = {
            ast.Module,
            ast.Assign,
            ast.Expr,
            ast.Return,
            ast.If,
            ast.For,
            ast.Pass,
            ast.Constant,
            ast.Name,
            ast.List,
            ast.Tuple,
            ast.Dict,
            ast.Subscript,
            ast.Attribute,
            ast.BoolOp,
            ast.UnaryOp,
            ast.Compare,
            ast.BinOp,
            ast.Call,
            ast.Load,
            ast.Store,
            ast.keyword,
            ast.And,
            ast.Or,
            ast.Not,
            ast.USub,
            ast.UAdd,
            ast.Eq,
            ast.NotEq,
            ast.Lt,
            ast.LtE,
            ast.Gt,
            ast.GtE,
            ast.In,
            ast.NotIn,
            ast.Add,
            ast.Sub,
            ast.Mult,
            ast.Div,
            ast.Mod,
        }
        for node in nodes:
            if type(node) not in allowed:
                raise ScriptValidationError(
                    f"unsupported syntax: {type(node).__name__}"
                )
            if isinstance(node, ast.Assign) and (
                len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name)
            ):
                raise ScriptValidationError(
                    f"line {node.lineno}: only single-name assignment is supported"
                )
            if isinstance(node, ast.For):
                if not isinstance(node.target, ast.Name):
                    raise ScriptValidationError(
                        f"line {node.lineno}: for target must be a name"
                    )
                if node.orelse:
                    raise ScriptValidationError(
                        f"line {node.lineno}: for.else is unsupported"
                    )
            if isinstance(node, ast.Dict) and any(key is None for key in node.keys):
                raise ScriptValidationError(
                    f"line {node.lineno}: dictionary unpacking is prohibited"
                )
        parents = {
            child: parent for parent in nodes for child in ast.iter_child_nodes(parent)
        }
        functions = {
            "call",
            "goal",
            "plan",
            "append",
            "json_encode",
            "concat_text",
            "replace_text",
        }
        for node in nodes:
            if not isinstance(node, ast.Call):
                continue
            if not isinstance(node.func, ast.Name) or node.func.id not in functions:
                raise ScriptValidationError(f"line {node.lineno}: unsupported function")
            if any(keyword.arg is None for keyword in node.keywords):
                raise ScriptValidationError(
                    f"line {node.lineno}: keyword unpacking is prohibited"
                )
            if len({keyword.arg for keyword in node.keywords}) != len(node.keywords):
                raise ScriptValidationError(
                    f"line {node.lineno}: duplicate argument field"
                )
            if node.func.id in {"call", "goal", "plan"}:
                parent = parents.get(node)
                if (
                    not isinstance(parent, (ast.Assign, ast.Expr, ast.Return))
                    or parent.value is not node
                ):
                    raise ScriptValidationError(
                        f"line {node.lineno}: program invocation must be a complete expression"
                    )
                if (
                    len(node.args) != 1
                    or not isinstance(node.args[0], ast.Constant)
                    or not isinstance(node.args[0].value, str)
                ):
                    raise ScriptValidationError(
                        f"line {node.lineno}: {node.func.id} requires one literal description or operation"
                    )
                if node.func.id in {"goal", "plan"} and any(
                    keyword.arg not in {"inputs", "output_type"}
                    for keyword in node.keywords
                ):
                    raise ScriptValidationError(
                        f"line {node.lineno}: {node.func.id} accepts only inputs and output_type"
                    )
            else:
                count = {"append": 2, "json_encode": 1, "replace_text": 3}.get(
                    node.func.id
                )
                if (
                    node.keywords
                    or not node.args
                    or count is not None
                    and len(node.args) != count
                ):
                    raise ScriptValidationError(
                        f"line {node.lineno}: invalid {node.func.id} argument structure"
                    )
        if self._tree_depth(tree) > self.max_nesting:
            raise ScriptValidationError("AST nesting limit exceeded")

    def _tree_depth(self, node, depth=0):
        children = list(ast.iter_child_nodes(node))
        return max([depth] + [self._tree_depth(child, depth + 1) for child in children])
