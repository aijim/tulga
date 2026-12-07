"""Bridge an AppWorld submission to a local reactive task's lifecycle."""


def finalize_appworld_submission(agent, backend, task_id):
    """Stop after a confirmed external submission, without claiming goal success.

    This adapter is for plain terminal reactive benchmark tasks. Completion
    contracts, semantic verification and conversational tasks require their
    own host policy and are intentionally not bypassed here.
    """
    runtime = agent._controller.runtime
    frame = runtime.frames[task_id]
    state = runtime.agent_state.get('__flat_reactive__', {}).get(task_id)
    if frame.status != 'active' or not state:
        return False
    if state.get('conversational') or state.get('semantic_verification') or state.get('completion_contract') is not None:
        raise ValueError('automatic AppWorld submission finalization requires a plain terminal task')
    history = state.get('history') or []
    last = history[-1] if history else {}
    if last.get('action') != 'supervisor__complete_task':
        return False
    result_view = last.get('result') or {}
    binding_id = result_view.get('id')
    if not isinstance(binding_id, str):
        return False
    binding = runtime.retrieve_binding(task_id, binding_id)
    if binding.resolution != 'resolved' or binding.validity != 'valid':
        return False
    result = binding.value
    if not isinstance(result, dict) or result.get('status') != 'completed':
        return False
    if not backend.world.task_completed():
        return False
    # This marks local execution ended after a recorded submission. It does not
    # say that the model declared success or that the evaluator will pass.
    runtime.complete_task(task_id, outputs=[binding_id])
    state['terminal_source'] = 'appworld_submission'
    return True
