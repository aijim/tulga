"""Opt-in test of Tulga's existing semantic completion assessment."""
from experiments.performance_appworld_runner import main
from tulga import TulgaAgent


def enable_completion_assessment():
    original_submit = TulgaAgent.submit

    def submit(self, goal, **kwargs):
        if kwargs.get('execution_mode') == 'reactive':
            kwargs['semantic_verification'] = True
        return original_submit(self, goal, **kwargs)

    TulgaAgent.submit = submit


if __name__ == '__main__':
    enable_completion_assessment()
    main()
