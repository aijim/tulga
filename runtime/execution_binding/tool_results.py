import json
from copy import deepcopy

def bind_tool_result(store, binding_id, tool_message, action):
    evidence = {'tool_call_id': tool_message.id, 'action': deepcopy(action), 'raw_observation': tool_message.content}
    if tool_message.error or tool_message.execution_status != 'executed':
        return store.invalidate(binding_id, f'tool call failed: {tool_message.content}', evidence)
    try:
        value = json.loads(tool_message.content)
    except (json.JSONDecodeError, TypeError):
        value = tool_message.content
    return store.resolve(binding_id, value, evidence)
