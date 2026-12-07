"""Development-only test of a generic credential and completion instruction."""
from experiments.performance_appworld_runner import APPWORLD_CONSTRAINTS, main

APPWORLD_CONSTRAINTS.append(
    'If an app requires credentials, check the documented supervisor profile and '
    'account-password APIs before concluding that access is unavailable. Before '
    'submitting task completion, check whether the requested work and answer are '
    'supported by the tool results; do not claim success for unfinished work.'
)

if __name__ == '__main__':
    main()
