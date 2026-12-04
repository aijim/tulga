from simulator.environment import Environment

def make_environment():
    return Environment({'project': 'Alpha', 'completed': 7, 'total': 10})

def run_workflow(environment):
    total = environment.query('total')
    return {'project': environment.query('project'), 'completion': environment.query('completed') / total if total else None}
