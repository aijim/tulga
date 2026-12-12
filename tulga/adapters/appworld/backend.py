"""AppWorld's authorized documented APIs through TULGA's capability interface.

An AppWorld world instance is supplied by the host. No benchmark ground truth or
unrestricted model code is exposed. Official evaluator is host-only.
"""

from tulga.contracts.validation import OperationPreparationError


import hashlib
import json
import re
from collections.abc import Mapping
from copy import deepcopy
from datetime import datetime
from jsonschema import Draft202012Validator, ValidationError

from tulga.capabilities.arithmetic import calculate_exact_spec
from tulga.capabilities.collections import transform_collection
from tulga.adapters.appworld.plan_workframe import (
    lower_operation,
    plan_parameters_schema,
    plan_admission_description,
    validate_plan_arguments,
)
from tulga.core.information_manager import (
    normalize_coverage,
    project_coverage,
    unknown_metadata,
)

SUBMISSION_GUIDANCE = (
    "If the task asks for a single numeric quantity, pass a bare JSON number as answer, "
    'for example {"answer":12.5}. Omit currency symbols, units, separators, and explanatory prose. '
    "A reference to an exact calculator's decimal value also supplies a plain scalar. "
    "Preserve text or list answers when the task asks for them. For action-only tasks, omit answer."
)

# AppWorld's requester can serialize this particular HTTP 400 before its
# normal exception path. Other message-only responses can be valid successes.
_NON_ASCII_ACCESS_TOKEN_ERROR = "The access_token must be an ASCII string."
_PAGE_ORDERING = {
    "venmo__show_social_feed": {
        "field": "created_at",
        "type": "datetime",
        "direction": "descending",
    },
}
# Verified API semantics. These searches rank even nonmatching candidates.
_RANKED_USER_SEARCHES = {"venmo__search_users", "venmo__search_friends"}


def _page_datetime(value, location):
    """Compare AppWorld's timezone-free source dates without guessing a timezone."""
    try:
        # Python 3.10 cannot parse a trailing Z. Recognize UTC consistently so
        # every supported version reports the same timezone-contract violation.
        utc_suffix = isinstance(value, str) and value.endswith("Z")
        parsed = datetime.fromisoformat(value[:-1] + "+00:00" if utc_suffix else value)
        if utc_suffix and parsed.tzinfo is None:
            # A date-only string followed by Z is not an ISO datetime. Do not
            # accidentally accept it as a naive time after replacing the suffix.
            raise OperationPreparationError(
                "UTC suffix requires a timezone-bearing datetime"
            )
    except (TypeError, ValueError) as exc:
        raise OperationPreparationError(
            f"{location}: must be an ISO datetime string"
        ) from exc
    if parsed.tzinfo is not None:
        raise OperationPreparationError(
            f"{location}: must be a timezone-free ISO datetime matching AppWorld's "
            "source-local timestamps; timezone-bearing values cannot be compared "
            "without an explicit source timezone"
        )
    return parsed


def _response_shape(value):
    """Describe documentation examples without presenting their placeholder values as data."""
    if isinstance(value, dict):
        return {key: _response_shape(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_response_shape(value[0])] if value else []
    return {
        str: "string",
        int: "integer",
        float: "number",
        bool: "boolean",
        type(None): "null",
    }[type(value)]


class AppWorldBackend:
    def __init__(self, world):
        self.world = world
        self.last_plan_admission = None
        self.docs = {}
        for item in world.task.api_docs.function_calling():
            function = item.get("function", {})
            name = function.get("name")
            if not isinstance(name, str) or not re.fullmatch(
                r"[A-Za-z][A-Za-z0-9_]*__[A-Za-z][A-Za-z0-9_]*", name
            ):
                raise ValueError("invalid API name")
            if name in self.docs:
                raise ValueError("duplicate API name")
            schema = deepcopy(function.get("parameters", {}))
            Draft202012Validator.check_schema(schema)
            self.docs[name] = {
                "schema": schema,
                "description": function.get("description", ""),
            }
            api_docs = world.task.api_docs
            if isinstance(api_docs, Mapping):
                app, api = name.split("__", 1)
                responses = (
                    api_docs.get(app, {}).get(api, {}).get("response_schemas", {})
                )
                if "success" in responses:
                    self.docs[name]["response_shape"] = _response_shape(
                        responses["success"]
                    )

    def list_capabilities(self):
        pagination = self.pagination_contracts()
        capabilities = [
            {
                "name": name,
                "execution_type": "unknown",
                "description": doc["description"]
                + (
                    " " + SUBMISSION_GUIDANCE
                    if name == "supervisor__complete_task"
                    else ""
                )
                + self._page_description(name, pagination)
                + (
                    " Query ranks candidates and may return nonmatching users. "
                    "Returned records are not an exact-match or relationship filter; "
                    "compare their identifiers with the requested identifier. "
                    "No exact match on a partial page does not prove absence. "
                    "For an exact email account lookup, use venmo__show_profile."
                    if name in _RANKED_USER_SEARCHES
                    else ""
                )
                + (
                    " Documented success shape at value.parsed_output "
                    "(illustrative, not observed data): "
                    + json.dumps(
                        doc["response_shape"], ensure_ascii=False, separators=(",", ":")
                    )
                    if "response_shape" in doc
                    else ""
                )
                + " Standalone calls use arguments_json as a JSON string encoding this API schema: "
                + json.dumps(doc["schema"], ensure_ascii=False),
                "inputs": {"arguments_json": "str"},
            }
            for name, doc in self.docs.items()
        ]
        capabilities.extend(
            [
                {
                    "name": "collect_pages",
                    "execution_type": "unknown",
                    "description": (
                        "Collect a bounded batch from a trusted read-only list API. "
                        "Arguments omit page_index and page_limit. max_pages is an integer from 1 to 50. "
                        "Returns items, complete, and stop_reason. A failed page also reports page_error. "
                        "The result's coverage reports lookup_status separately from the collector's status. "
                        'To continue an incomplete result, pass "$continuation":"$previous.value.continuation" '
                        "inside arguments with the same API arguments. Reuse the previous items and append "
                        "the new batch. reached_end means the collection has no more pages. "
                        "complete means this call alone contains the entire collection. "
                        "For an API marked as ordered by a descending datetime, set "
                        'arguments["$stop_at_or_before"] to a timezone-free ISO datetime '
                        "matching AppWorld's source-local timestamps for the lower bound. "
                        "Timezone-bearing cutoffs are rejected; no source timezone is assumed. "
                        "That includes the boundary page and stops when the oldest value reaches the bound. "
                        "A met cutoff covers items strictly newer than it. Filter the returned items to your interval. "
                        f"Supported APIs: {', '.join(pagination) or 'none in this world'}. "
                        "Authenticate first when the API requires access_token. "
                        "Reuse a local result with a reference such as $library.value.items."
                    ),
                    "inputs": {
                        "action": "str",
                        "arguments": "dict",
                        "max_pages": "int",
                    },
                },
                {
                    "name": "transform_collection",
                    "execution_type": "pure_computation",
                    "description": (
                        "Apply bounded deterministic collection operations: pluck, unique, union, "
                        "intersection, difference, filter, sort, take, select, and count. "
                        "Supply native JSON arrays, not JSON-encoded strings. data is an array "
                        "or a reference to an array. others is an array of arrays or array references; "
                        "use [] when no secondary arrays are needed. "
                        'Example arguments: {"data":"$first.value.items","others":["$second.value.items"],'
                        '"operations":[{"op":"union","other":0},{"op":"count"}]}. '
                        "Set operations use a zero-based other list index. Intersection and difference "
                        "can compare different shapes using path for the left and other_path for the right, "
                        'e.g. {"op":"intersection","path":["id"],"other":0,"other_path":[]} '
                        "keeps records whose id is in the supplied list of scalar IDs. "
                        "Use operation names op/path, or operation/field as equivalent spellings. "
                        "Paths are arrays of field names or indices; [] selects the whole item. "
                        'Accepted forms: {"op":"pluck","path":["ids"],"flatten":true} '
                        "(flatten is optional, defaults to false, and requires list-valued fields); "
                        '{"op":"unique","path":[]}; {"op":"union","other":0,"path":[]}; '
                        '{"op":"intersection","other":0,"path":["id"],"other_path":[]}; '
                        '{"op":"difference","other":0,"path":["id"],"other_path":[]}; '
                        '{"op":"filter","path":["liked"],"comparison":"eq","value":true} '
                        "(comparisons: eq, ne, lt, le, gt, ge, in; in requires an array value); "
                        '{"op":"sort","path":[],"order":"ascending"} '
                        "(path and order required; order is ascending or descending); "
                        '{"op":"take","count":5}; {"op":"select","fields":["id","title"]}; '
                        '{"op":"count"} (must be last). Set-operation path defaults to []; '
                        "other_path defaults to path. Pipelines contain 1 to 32 operations. "
                        "For AppWorld Spotify data, song items use song_id and album/playlist items use song_ids. "
                        "data and others may contain binding references such as $library.value.items."
                    ),
                    "inputs": {
                        "data": "json",
                        "others": "json",
                        "operations": "list",
                    },
                },
                {
                    "name": "calculate_exact",
                    "execution_type": "pure_computation",
                    "description": (
                        "Perform bounded exact decimal arithmetic. Pass spec as a JSON object "
                        "with operation, values, and places, plus optional rounding. "
                        'For stored values, use a whole array reference, e.g. {"spec":{"operation":"sum",'
                        '"values":"$likes.value","places":0}}. '
                        "Use an array of 1 to 1000 integers or decimal strings, with no exponent notation. "
                        "Use decimal strings for fractional values. Each value may have up to 24 integer "
                        "digits and 12 fractional digits. Set places to an integer from 0 to 12. "
                        "Rounding is half_even by default or half_up. Operations are sum, mean, divide "
                        "(also division), percentage, and round. Divide and percentage take exactly "
                        "two values with a nonzero second value. Percentage computes first / second * 100. "
                        "Round takes one value. The result's value is a decimal string. "
                        'Example spec contents: {"operation":"sum","values":[12,"3.75",5],"places":2} '
                        'returns "20.75"; {"operation":"percentage","values":[2,3],"places":1} returns "66.7".'
                    ),
                    "inputs": {"spec": "dict"},
                },
                {
                    "name": "execute_plan",
                    "execution_type": "unknown",
                    "description": (
                        plan_admission_description()
                        + " Use script with optional inputs and recovery_bindings. "
                        "Use the same registered Call arguments as direct tools. For documented APIs, "
                        'use call("app__api", arguments_json=json_encode({"field": local_value})). '
                        "Other primitives use their declared keyword arguments. "
                        "Supported control is assignment, bounded for, if/else and return. "
                        "An if condition can inspect observed fields; return exits the whole Plan immediately. "
                        "break, arbitrary Python, nested goal/plan calls and terminal submission are not exposed. "
                        "The helper append returns a new list: assign rows = append(rows, row). "
                        "Calling append(rows, row) alone leaves rows unchanged. "
                        "Return exactly one value, including an object or collection; no outputs wrapper is required. "
                        "Inputs are local variables; pass caller bindings explicitly in inputs. "
                        "Declare recovery_bindings to retain completed local progress after a failure. "
                        "A failed assignment preserves its previous committed value. "
                        "Earlier successful effects remain evidence when a later call fails. "
                        "Use exact conditions for observation-dependent actions. Call supervisor__complete_task "
                        "separately after the Plan returns. Each API call consumes its own environment cell."
                    ),
                    "inputs": {
                        "script": "str",
                        "inputs": "dict",
                        "recovery_bindings": "list",
                    },
                },
            ]
        )
        # Put bounded deterministic operations first.  The AppWorld catalog can
        # contain hundreds of APIs; keeping these high-value operations at the
        # front makes the model-visible contract discoverable without changing
        # authorization or the Controller.
        return capabilities[-4:] + capabilities[:-4]

    def _schema_page_contract(self, name):
        properties = self.docs[name]["schema"].get("properties", {})
        if not {"page_index", "page_limit"} <= properties.keys():
            return None
        return {"index_key": "page_index", "size_key": "page_limit"}

    def _page_description(self, name, contracts):
        contract = contracts.get(name) or self._schema_page_contract(name)
        if contract is None:
            return ""
        description = (
            " This call returns one numbered page. value.page reports page_index, page_size, "
            "has_more, and continuation, while value.parsed_output contains the page items. "
            "has_more is null if further pages are possible but unconfirmed. "
            "For the next page, merge the continuation fields into the same API arguments."
        )
        if name in contracts:
            description += " Use collect_pages for bounded multi-page results."
        if ordering := contract.get("ordering"):
            description += (
                f" Results are ordered by {ordering['field']} ({ordering['type']}, "
                f"{ordering['direction']}). collect_pages supports a datetime lower bound for this API."
            )
        return description

    def prepare_api_call(self, name, arguments, information):
        """Resolve application payload references before external JSON encoding."""
        from tulga.contracts import Call, Spawn
        from tulga.core.response_grounding.preparation import reference_errors
        from tulga.core.information_manager import parse_reference

        if set(arguments) != {"arguments_json"}:
            raise OperationPreparationError(
                "arguments.arguments_json: required API wrapper; use the declared capability schema"
            )
        raw = arguments["arguments_json"]
        wrapper_errors = reference_errors(arguments, information, location="arguments")
        if wrapper_errors:
            raise OperationPreparationError("\n".join(wrapper_errors))
        root_source = information.metadata(raw) if parse_reference(raw) else None
        if root_source is not None:
            raw = information.resolve(raw, location="arguments.arguments_json")
        try:
            payload = self._decode_api_arguments(raw)
        except json.JSONDecodeError as exc:
            raise OperationPreparationError(
                f"arguments.arguments_json: invalid JSON at line {exc.lineno}, column {exc.colno}"
            ) from exc
        problems = reference_errors(
            payload, information, location="arguments.arguments_json"
        )
        if problems:
            raise OperationPreparationError("\n".join(problems))
        source = information.metadata(payload)
        if root_source is not None:
            source = unknown_metadata({"wrapper": root_source, "payload": source})
        source["coverage"] = [
            {**annotation, "path": []} for annotation in source["coverage"]
        ]
        resolved = information.resolve(payload, location="arguments.arguments_json")
        try:
            encoded = {
                "arguments_json": json.dumps(
                    resolved, ensure_ascii=False, allow_nan=False
                )
            }
        except (TypeError, ValueError) as exc:
            raise OperationPreparationError(
                f"arguments.arguments_json: payload must be finite JSON: {exc}"
            ) from exc
        self.validate(name, encoded)
        return Spawn(Call(name, encoded), input_metadata={"arguments_json": source})

    def lower_operation(self, name, arguments, information):
        return lower_operation(self, name, arguments, information)

    def output_metadata(self, name, arguments, result, inputs):
        """Reviewed source-coverage rules; never infer goal-relative completeness."""
        dependencies = unknown_metadata(inputs).get("provenance", {})
        if name == "collect_pages":
            source = result["coverage"]
            return {
                "provenance": dependencies,
                "coverage": [
                    {
                        "path": ["value", "items"],
                        "status": source["state"],
                        "scope": source["scope"],
                    }
                ],
            }
        if name == "transform_collection":
            operations = self._normalize_collection_operations(
                arguments["operations"], len(arguments["others"])
            )
            annotations = list(inputs.get("data", {}).get("coverage", ()))
            for operation in operations:
                if operation.get("op") in {"union", "intersection", "difference"}:
                    annotations.extend(
                        project_coverage(
                            inputs.get("others", {}).get("coverage", ()),
                            [operation["other"]],
                        )
                    )
            only_count = len(operations) == 1 and operations[0].get("op") == "count"
            if only_count:
                # Population size does not depend on the quality of unused item fields.
                annotations = [item for item in annotations if not item["path"]]
            projected = []
            for item in annotations:
                item = dict(item)
                if item["path"] and item["status"] != "not_applicable":
                    # Reindexing/flattening arbitrary per-item annotations is not claimed.
                    item = {**item, "status": "unknown"}
                projected.append({**item, "path": ["value"]})
            return {
                "provenance": dependencies,
                "coverage": normalize_coverage(
                    projected
                    or [
                        {
                            "path": ["value"],
                            "status": (
                                "unknown"
                                if inputs.get("data", {})
                                .get("provenance", {})
                                .get("sources")
                                else "not_applicable"
                            ),
                            "scope": None,
                        }
                    ]
                ),
            }
        if name == "calculate_exact":
            annotations = project_coverage(
                inputs.get("spec", {}).get("coverage", ()), ["values"]
            )
            return {
                "provenance": dependencies,
                "coverage": normalize_coverage(
                    [{**item, "path": ["value", "value"]} for item in annotations]
                    or [
                        {
                            "path": ["value", "value"],
                            "status": (
                                "not_applicable"
                                if not dependencies.get("sources")
                                else "unknown"
                            ),
                            "scope": None,
                        }
                    ]
                ),
            }
        if "value" in result and "parsed_output" in result["value"]:
            payload = self._decode_api_arguments(arguments["arguments_json"])
            scope = {
                "api": name,
                "query": hashlib.sha256(
                    json.dumps(payload, sort_keys=True).encode()
                ).hexdigest(),
            }
            page = result["value"].get("page")
            status = (
                "complete"
                if page
                and page.get("page_index") == 0
                and page.get("has_more") is False
                else "unknown"
            )
            return {
                "provenance": dependencies,
                "coverage": [
                    {
                        "path": ["value", "parsed_output"],
                        "status": status,
                        "scope": scope,
                    }
                ],
            }
        return unknown_metadata(inputs)

    def native_parameters(self, name):
        if name == "execute_plan":
            return plan_parameters_schema(self.control_forbidden_action_names())

    @staticmethod
    def confirms_result(result):
        return isinstance(result, dict) and result.get("status") == "completed"

    def control_forbidden_action_names(self):
        # A terminal submission must return to the outer host lifecycle.
        return ("supervisor__complete_task",)

    def pagination_contracts(self):
        # Explicitly reviewed read-only AppWorld list APIs. Other APIs need a
        # trusted host contract before they can be used with collect_pages.
        names = (
            "spotify__show_song_library",
            "spotify__show_album_library",
            "spotify__show_playlist_library",
            "spotify__search_songs",
            "spotify__show_liked_songs",
            "spotify__show_liked_albums",
            "spotify__show_liked_playlists",
            "spotify__show_following_artists",
            "spotify__show_recommendations",
            "venmo__show_transactions",
            "venmo__show_social_feed",
            "venmo__show_sent_payment_requests",
            "venmo__search_friends",
            "venmo__search_users",
            "simple_note__search_notes",
            "phone__search_contacts",
        )
        return {
            name: {
                "index_key": "page_index",
                "size_key": "page_limit",
                "page_size": 20,
                "start_index": 0,
                "result_path": ["value", "parsed_output"],
                "wrapped_json": True,
                **(
                    {"ordering": dict(_PAGE_ORDERING[name])}
                    if name in _PAGE_ORDERING
                    else {}
                ),
            }
            for name in names
            if name in self.docs
        }

    def validate(self, name, args):
        if name == "collect_pages":
            if (
                not isinstance(args, dict)
                or set(args) != {"action", "arguments", "max_pages"}
                or not isinstance(args["action"], str)
                or not isinstance(args["arguments"], dict)
                or type(args["max_pages"]) is not int
                or not 1 <= args["max_pages"] <= 50
            ):
                raise OperationPreparationError("invalid collect_pages arguments")
            if args["action"] not in self.pagination_contracts():
                raise OperationPreparationError(
                    "action has no trusted pagination contract"
                )
            if any(key in args["arguments"] for key in ("page_index", "page_limit")):
                raise OperationPreparationError(
                    "collect_pages manages pagination arguments"
                )
            if (stop_at := args["arguments"].get("$stop_at_or_before")) is not None:
                if self.pagination_contracts()[args["action"]].get("ordering") is None:
                    raise OperationPreparationError(
                        "datetime stopping requires a trusted descending datetime order"
                    )
                _page_datetime(stop_at, "arguments.$stop_at_or_before")
            return deepcopy(args)
        if name == "transform_collection":
            if not isinstance(args, dict) or set(args) != {
                "data",
                "others",
                "operations",
            }:
                raise OperationPreparationError(
                    "transform_collection requires data, others, and operations"
                )
            if not isinstance(args["others"], list):
                raise OperationPreparationError(
                    "transform_collection others must be a JSON array; use [] if unused"
                )
            if not isinstance(args["operations"], list):
                raise OperationPreparationError(
                    "transform_collection operations must be a JSON array"
                )
            return deepcopy(args)
        if name == "calculate_exact":
            if (
                not isinstance(args, dict)
                or set(args) != {"spec"}
                or not isinstance(args["spec"], dict)
            ):
                raise OperationPreparationError(
                    "calculate_exact requires a spec object with operation, values, and places"
                )
            return deepcopy(args)
        if name == "execute_plan":
            validate_plan_arguments(args, self.control_forbidden_action_names())
            return deepcopy(args)
        if name not in self.docs:
            raise OperationPreparationError(
                "API is not authorized or documented for this task"
            )
        if (
            not isinstance(args, dict)
            or set(args) != {"arguments_json"}
            or not isinstance(args["arguments_json"], str)
            or len(args["arguments_json"]) > 32000
        ):
            raise OperationPreparationError(
                "arguments_json must be a bounded JSON object string"
            )
        parsed = self._decode_api_arguments(args["arguments_json"])
        self.validate_api_argument_names(name, parsed)
        try:
            Draft202012Validator(self.docs[name]["schema"]).validate(parsed)
        except ValidationError as exc:
            path = ".".join(str(part) for part in exc.absolute_path)
            raise OperationPreparationError(
                f"arguments.arguments_json{'.' + path if path else ''}: {exc.message}"
            ) from exc
        return dict(args)

    def validate_api_argument_names(self, name, arguments):
        properties = self.docs[name]["schema"].get("properties")
        if properties is not None and (unknown := arguments.keys() - properties.keys()):
            raise OperationPreparationError(
                "unsupported API arguments: " + ", ".join(sorted(unknown))
            )

    @staticmethod
    def _decode_api_arguments(raw):
        if isinstance(raw, str):
            if len(raw) > 32000:
                raise OperationPreparationError(
                    "arguments_json must be a bounded JSON object string"
                )
            try:
                raw = json.loads(
                    raw,
                    parse_constant=lambda _: (_ for _ in ()).throw(
                        OperationPreparationError("non-finite number")
                    ),
                )
            except OperationPreparationError:
                raise
            except (ValueError, RecursionError) as exc:
                raise OperationPreparationError(
                    "arguments_json: invalid JSON value or parser limit"
                ) from exc
        if not isinstance(raw, dict):
            raise OperationPreparationError("API arguments must be an object")
        return raw

    def execute(self, name, args, execution_id):
        if name == "execute_plan":
            raise ValueError("execute_plan must be lowered to a Plan WorkFrame")
        if name in {
            "collect_pages",
            "transform_collection",
            "calculate_exact",
        }:
            resolved = self.validate(name, args)
            if name == "collect_pages":
                result = self._collect_pages(**resolved)
            elif name == "transform_collection":
                resolved["operations"] = self._normalize_collection_operations(
                    resolved["operations"], len(resolved["others"])
                )
                result = {
                    "status": "completed",
                    "value": transform_collection(**resolved),
                }
            else:
                result = {
                    "status": "completed",
                    "value": calculate_exact_spec(**resolved),
                }
            result["execution_id"] = execution_id
            return result
        self.validate(name, args)
        app, api = name.split("__", 1)
        payload = self._decode_api_arguments(args["arguments_json"])
        # A fixed host-generated call contains only schema-validated JSON literals;
        # model-generated Python is never accepted. AppWorld owns execution, logs,
        # interaction limits, world state and the official evaluator.
        code = "print(apis." + app + "." + api + "(**" + repr(payload) + "))"
        output = self.world.execute(code)
        # AppWorld reports cell failures as strings, including timeouts.  Their
        # effects may be unknown, so do not claim that execution was safe to retry.
        if output.startswith("Execution failed. Traceback:"):
            return {"status": "failed", "error": output}
        value = {"output": output, "api": name, "execution_id": execution_id}
        try:
            parsed = json.loads(
                output,
                parse_constant=lambda _: (_ for _ in ()).throw(
                    ValueError("non-finite number")
                ),
            )
        except (ValueError, TypeError):
            pass
        else:
            if parsed == {"message": _NON_ASCII_ACCESS_TOKEN_ERROR}:
                return {
                    "status": "failed",
                    "error": f"Response status code is 400: {_NON_ASCII_ACCESS_TOKEN_ERROR}",
                }
            value["parsed_output"] = parsed
            contract = self.pagination_contracts().get(
                name
            ) or self._schema_page_contract(name)
            if isinstance(parsed, list) and contract is not None:
                value["page"] = self._page_metadata(
                    name, payload, contract, len(parsed)
                )
        return {"status": "completed", "value": value}

    def _page_metadata(self, name, arguments, contract, count):
        index_key, size_key = contract["index_key"], contract["size_key"]
        properties = self.docs[name]["schema"].get("properties", {})
        index = arguments.get(index_key, properties.get(index_key, {}).get("default"))
        size = arguments.get(size_key, properties.get(size_key, {}).get("default"))
        has_more = False if type(size) is int and count < size else None
        continuation = None
        if has_more is None and type(index) is int and type(size) is int:
            continuation = {index_key: index + 1, size_key: size}
        page = {
            "page_index": index,
            "page_size": size,
            "has_more": has_more,
            "continuation": continuation,
        }
        if ordering := contract.get("ordering"):
            page["ordering"] = dict(ordering)
        return page

    @staticmethod
    def _normalize_collection_operations(operations, other_count):
        normalized = []
        for operation in operations:
            if isinstance(operation, dict):
                operation = dict(operation)
                if "op" not in operation and "operation" in operation:
                    operation["op"] = operation.pop("operation")
                if "path" not in operation and isinstance(operation.get("field"), str):
                    field = operation.pop("field")
                    operation["path"] = ["song_ids" if field == "songs" else field]
            if (
                isinstance(operation, dict)
                and operation.get("op") == "union"
                and "other" not in operation
            ):
                normalized.extend(
                    {**operation, "other": index} for index in range(other_count)
                )
            else:
                normalized.append(operation)
        return normalized

    def _collect_pages(self, action, arguments, max_pages):
        contract = self.pagination_contracts()[action]
        continuation = arguments.pop("$continuation", None)
        ordering = contract.get("ordering")
        stop_at = arguments.pop("$stop_at_or_before", None)
        cutoff = None
        if stop_at is not None:
            if ordering is None:
                raise ValueError(
                    "datetime stopping requires a trusted descending datetime order"
                )
            cutoff = _page_datetime(stop_at, "arguments.$stop_at_or_before")
        # The optional order metadata does not change which page a cursor names.
        query_contract = {
            key: value for key, value in contract.items() if key != "ordering"
        }
        query = hashlib.sha256(
            json.dumps(
                [action, arguments, query_contract],
                sort_keys=True,
                allow_nan=False,
            ).encode()
        ).hexdigest()
        start = contract["start_index"]
        if continuation is not None:
            if (
                not isinstance(continuation, dict)
                or set(continuation) != {"query", "next_page"}
                or continuation["query"] != query
                or type(continuation["next_page"]) is not int
                or not start <= continuation["next_page"] <= 2**31 - 51
            ):
                raise ValueError(
                    "pagination continuation must match the original query"
                )
            start = continuation["next_page"]
        items = []
        pages_completed = 0
        stop_reason = "page_limit"
        page_error = None
        oldest = None
        condition_met = False
        world_limit = getattr(self.world, "max_interactions", None)
        for page_index in range(start, start + max_pages):
            if world_limit is not None and self.world.num_interactions >= world_limit:
                stop_reason = "world_interaction_limit"
                break
            payload = dict(arguments)
            payload[contract["index_key"]] = page_index
            payload[contract["size_key"]] = contract["page_size"]
            execution_id = f"collect:{action}:{page_index}"
            result = self.execute(
                action,
                {"arguments_json": json.dumps(payload, ensure_ascii=False)},
                execution_id,
            )
            if result.get("status") != "completed":
                stop_reason = "page_error"
                page_error = result["error"]
                break
            current = result
            for part in contract["result_path"]:
                current = current[part]
            if not isinstance(current, list) or len(current) > contract["page_size"]:
                raise ValueError("pagination contract returned an invalid page")
            if cutoff is not None and current:
                try:
                    times = []
                    for index, item in enumerate(current):
                        location = f"page[{index}].{ordering['field']}"
                        if not isinstance(item, dict) or ordering["field"] not in item:
                            raise ValueError(f"{location}: required datetime field")
                        times.append(_page_datetime(item[ordering["field"]], location))
                    chronological = (oldest is None or oldest >= times[0]) and all(
                        left >= right for left, right in zip(times, times[1:])
                    )
                    if not chronological:
                        raise ValueError(
                            f"page did not satisfy the descending datetime contract for {ordering['field']}"
                        )
                    oldest = times[-1]
                    condition_met = oldest <= cutoff
                except ValueError as exc:
                    stop_reason = "page_error"
                    page_error = str(exc)
                    break
            items.extend(current)
            pages_completed += 1
            if len(current) < contract["page_size"]:
                stop_reason = "short_page"
                break
            if condition_met:
                stop_reason = "stop_condition"
                break
        reached_end = stop_reason == "short_page"
        value = {
            "items": items,
            "complete": reached_end and start == contract["start_index"],
            "reached_end": reached_end,
            "pages_completed": pages_completed,
            "start_page": start,
            "page_size": contract["page_size"],
            "stop_reason": stop_reason,
        }
        if ordering:
            value["ordering"] = dict(ordering)
        if cutoff is not None:
            value["stop_condition_met"] = condition_met
        if not reached_end:
            value["continuation"] = {
                "query": query,
                "next_page": start + pages_completed,
            }
        if page_error is not None:
            value["page_error"] = page_error
        coverage = {key: item for key, item in value.items() if key != "items"}
        coverage["action"] = action
        coverage["scope"] = {"api": action, "query": query}
        if stop_at is not None:
            coverage["stop_at_or_before"] = stop_at
        coverage["state"] = (
            "complete"
            if value["complete"]
            else "partial" if pages_completed else "unknown"
        )
        if page_error is not None:
            coverage["lookup_status"] = "failed"
            coverage["page_error"] = (
                page_error.strip().splitlines()[-1][:300] if page_error.strip() else ""
            )
        else:
            coverage["lookup_status"] = (
                "succeeded" if pages_completed else "not_started"
            )
        return {"status": "completed", "value": value, "coverage": coverage}

    def require_task_completion(self):
        """Reject a local final response until AppWorld's public task is complete."""
        if not self.world.task_completed():
            raise OperationPreparationError(
                "AppWorld task is still active. Call supervisor__complete_task with an answer when required before responding."
            )

    def map_reactive_output(self, response, context):
        """Parse a Controller Goal response and enforce AppWorld completion."""
        from tulga.core.response_grounding.parser import parse_json

        decision = (
            parse_json(response, "AppWorld decision")
            if isinstance(response, str)
            else response
        )
        if not isinstance(decision, dict) or decision.get("kind") not in (
            "tool",
            "respond",
        ):
            raise OperationPreparationError("response must be a tool call or response")
        if (
            isinstance(decision, dict)
            and decision.get("kind") == "tool"
            and decision.get("name") in self.docs
        ):
            args = decision.get("arguments")
            if isinstance(args, dict) and "arguments_json" not in args:
                # AppWorld exposes one documented wrapper field for every
                # native API. Accept native-shaped arguments at this adapter
                # boundary, then keep the Controller operation contract strict.
                args["arguments_json"] = json.dumps(
                    {
                        key: value
                        for key, value in args.items()
                        if key != "arguments_json"
                    },
                    ensure_ascii=False,
                    allow_nan=False,
                )
                for key in tuple(args):
                    if key != "arguments_json":
                        del args[key]
            elif isinstance(args, dict) and isinstance(
                args.get("arguments_json"), dict
            ):
                # The wrapped API takes a JSON string, but native tool callers
                # sometimes supply the represented object. Preserve the value;
                # normal reference authorization and API-schema validation still apply.
                args["arguments_json"] = json.dumps(
                    args["arguments_json"], ensure_ascii=False, allow_nan=False
                )
        if isinstance(decision, dict) and decision.get("kind") == "respond":
            self.require_task_completion()
        return decision

    def poll(self, execution_id):
        raise KeyError("AppWorld calls complete synchronously")
