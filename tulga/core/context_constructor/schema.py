from copy import deepcopy
from tulga.contracts.validation import value_schema
from tulga.core.information_manager import reference_schema


def native_tools(operations, native_parameters=None):
    tools = []
    for operation in operations:
        properties = {
            name: value_schema(kind, reference_schema)
            for name, kind in operation["inputs"].items()
        }
        parameters = {
            "type": "object",
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        }
        if native_parameters is not None:
            declared = native_parameters(operation["name"])
            if declared is not None:
                parameters = deepcopy(declared)
        tools.append(
            {
                "type": "function",
                "name": operation["name"],
                "description": operation["description"] or operation["name"],
                "parameters": parameters,
                "strict": False,
            }
        )
    return tools
