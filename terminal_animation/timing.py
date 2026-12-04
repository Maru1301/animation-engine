"""Monotonic frame pacing with missed-frame recovery."""

import math
import time
from collections.abc import Callable


class FrameTimer:
    def __init__(
        self,
        fps: int,
        *,
        clock: Callable[[], float] = time.perf_counter,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not 30 <= fps <= 60:
            raise ValueError("FPS must be between 30 and 60")
        self._interval = 1 / fps
        self._clock = clock
        self._sleep = sleep
        self._previous: float | None = None
        self._deadline = 0.0

    def tick(self) -> float:
        now = self._clock()
        if self._previous is None:
            self._previous = now
            self._deadline = now + self._interval
            return 0.0

        while now < self._deadline:
            self._sleep(self._deadline - now)
            now = self._clock()

        # Skip deadlines missed by slow rendering instead of producing a burst.
        missed_intervals = math.floor((now - self._deadline) / self._interval)
        self._deadline += (missed_intervals + 1) * self._interval
        elapsed = now - self._previous
        self._previous = now
        return min(elapsed, 0.1)
