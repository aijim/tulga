"""Minimal workplace integration over the Controller runtime."""

from tulga import TulgaAgent


class WorkplaceControllerAgent(TulgaAgent):
    """Bind a workplace capability backend to typed Controller operations."""

    def __init__(self, model, backend, **options):
        super().__init__(model, backend, **options)
