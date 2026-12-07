"""Run the AppWorld harness with provider JSON-object mode enabled.

This is an opt-in experiment. JSON mode does not validate the decision schema;
the existing runtime and backend validation remain in force.
"""
from experiments.performance_appworld_runner import Client, main


def enable_json_mode():
    original_init = Client.__init__

    def init(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        original_create = self._client.responses.create

        def create(**body):
            body['text'] = {'format': {'type': 'json_object'}}
            return original_create(**body)

        self._client.responses.create = create

    Client.__init__ = init


if __name__ == '__main__':
    enable_json_mode()
    main()
