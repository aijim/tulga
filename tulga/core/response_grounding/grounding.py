from .parser import normalize_response
import json
from tulga.contracts import Call, ExecuteProgram, FinishGoal
from tulga.contracts.interfaces import ResponseGrounding


class IdentityGrounding:
    def ground(self, response, goal, context):
        if not isinstance(response, (ExecuteProgram, FinishGoal)):
            raise ValueError("model response is not a grounded Goal decision")
        return response


def ground_response(response, context, operations, decision_mapper=None):
    response = normalize_response(response)
    if decision_mapper is not None:
        response = decision_mapper(response, context)
    if response.get("kind") == "tool":
        name = response.get("name")
        if name not in operations.operations:
            raise ValueError("model selected an unknown operation")
        return ExecuteProgram(Call(name, response.get("arguments", {})))
    if response.get("kind") == "respond":
        value = response.get("text", "")
        contract = context.get("output_contract", {})
        output_type = contract.get("output_type", "json").lower()
        if contract.get("fields"):
            return FinishGoal(json.loads(value) if isinstance(value, str) else value)
        if output_type not in {"json", "any", "str", "string"} and isinstance(
            value, str
        ):
            value = json.loads(value)
        return FinishGoal({"result": value})
    raise ValueError("model response must be a tool call or response")
