"""Run the three deterministic simulation reference workflows."""
import json
from simulator import meeting_feedback, purchase_approval, project_reporting

def run():
    return {module.__name__.split('.')[-1]: module.run_workflow(module.make_environment()) for module in (meeting_feedback, purchase_approval, project_reporting)}

if __name__ == '__main__':
    print(json.dumps(run(), indent=2))
