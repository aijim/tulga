def interpret_observation(observation):
    if not isinstance(observation, dict) or 'type' not in observation:
        raise ValueError('observation must have a type')
    return dict(observation)
