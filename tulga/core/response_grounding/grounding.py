from .parser import normalize_response, parse_json
from tulga.contracts import Call, ExecuteProgram, FinishGoal
from tulga.contracts.interfaces import ResponseGrounding
from tulga.contracts.validation import OperationPreparationError


class IdentityGrounding:
    def ground(self, response, goal, context):
        if not isinstance(response, (ExecuteProgram, FinishGoal)):
            raise OperationPreparationError(
                "model response must be an ExecuteProgram or FinishGoal decision"
            )
        return response


def ground_response(response, context, operations, decision_mapper=None):
    response = normalize_response(response)
    if decision_mapper is not None:
        response = normalize_response(decision_mapper(response, context))
    if response["kind"] == "tool":
        name = response["name"]
        if name not in operations.operations:
            raise OperationPreparationError(
                f"decision.name: unknown capability {name!r}; choose a registered operation"
            )
        return ExecuteProgram(Call(name, response["arguments"]))
    value = response["text"]
    contract = context.get("output_contract", {})
    output_type = contract.get("output_type", "json").lower()
    if contract.get("fields"):
        value = parse_json(value, "final response") if isinstance(value, str) else value
        if not isinstance(value, dict):
            raise OperationPreparationError(
                "final response: named output contract requires an object"
            )
        return FinishGoal(value)
    if output_type not in {"json", "any", "str", "string"} and isinstance(value, str):
        value = parse_json(value, "final response")
    return FinishGoal({"result": value})
