def retrieve_history(memory, kind=None, limit=10):
    if limit < 0:
        raise ValueError('limit must be non-negative')
    return memory.retrieve(kind)[-limit:] if limit else []
