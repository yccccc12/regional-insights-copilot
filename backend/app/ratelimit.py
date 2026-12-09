import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable


class RateLimiter:
    """Sliding-window limit per key. In memory, so per process: use a shared store at scale."""

    def __init__(self, max_calls: int, window_seconds: float, clock: Callable[[], float] = time.monotonic) -> None:
        self.max_calls = max_calls
        self.window_seconds = window_seconds
        self._clock = clock
        self._calls: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = self._clock()
        with self._lock:
            calls = self._calls[key]

            while calls and now - calls[0] >= self.window_seconds:
                calls.popleft()
            
            if len(calls) >= self.max_calls:
                return False
            
            calls.append(now)
            
            return True


class RunLimiter:
    """At most max_runs agent runs at once, per process. A run keeps its slot until it has really stopped."""

    def __init__(self, max_runs: int) -> None:
        self._slots = threading.BoundedSemaphore(max_runs)

    def try_acquire(self) -> bool:
        return self._slots.acquire(blocking=False)

    def release(self) -> None:
        self._slots.release()
