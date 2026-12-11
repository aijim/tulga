"""Bridge an AppWorld submission to a local reactive task's lifecycle."""


def finalize_appworld_submission(agent, backend, task_id):
    """Stop after a confirmed external submission, without claiming goal success.

    This adapter is for plain terminal reactive benchmark tasks. Completion
    contracts, semantic verification and conversational tasks require their
    own host policy and are intentionally not bypassed here.
    """
    # AppWorld's supervisor submission is the domain completion event. The
    # Controller parent does not need an extra model turn after that child
    # operation succeeds; requiring one creates a spurious post-completion
    # decision failure.
    return backend.world.task_completed()
