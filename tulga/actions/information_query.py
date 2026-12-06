from tulga.actions.action_schema import Action

def query_action(environment):
    return Action('query', environment.query, ('key',))
