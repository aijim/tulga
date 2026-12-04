import heapq
import itertools

class EventQueue:
    def __init__(self):
        self._queue = []
        self._counter = itertools.count()

    def schedule(self, time, event):
        heapq.heappush(self._queue, (time, next(self._counter), event))

    def pop(self):
        time, _, event = heapq.heappop(self._queue)
        return time, event

    def __bool__(self):
        return bool(self._queue)
