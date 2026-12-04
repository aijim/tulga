from simulator.environment import Environment

def make_environment():
    return Environment({'amount': 1200, 'approval_limit': 1000, 'approver': 'manager'})

def run_workflow(environment):
    required = environment.query('amount') > environment.query('approval_limit')
    if required:
        environment.send_message(environment.query('approver'), 'Please approve purchase')
    return {'approval_required': required}
