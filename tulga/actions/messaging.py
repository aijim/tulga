from tulga.actions.action_schema import Action

def messaging_action(environment):
    return Action('send_message', environment.send_message, ('recipient', 'message'))
