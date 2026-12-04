from simulator.environment import Environment

def make_environment():
    return Environment({'attendees': ['John', 'Alice', 'Bob'], 'feedback': {'John': 4, 'Alice': 5, 'Bob': 3}})

def run_workflow(environment):
    attendees = environment.query('attendees')
    for person in attendees:
        environment.send_message(person, 'Please provide meeting feedback')
    feedback = environment.query('feedback')
    return {'attendees': attendees, 'responses': {p: feedback[p] for p in attendees if p in feedback}}
