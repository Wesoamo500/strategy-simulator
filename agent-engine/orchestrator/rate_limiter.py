from __future__ import annotations

import threading
import time


class TokenBucketRateLimiter:
    def __init__(self, capacity: int, refill_per_second: float):
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        if refill_per_second <= 0:
            raise ValueError("refill_per_second must be positive")
        self.capacity = capacity
        self.refill_per_second = refill_per_second
        self.tokens = float(capacity)
        self.updated_at = time.monotonic()
        self._lock = threading.Lock()

    @classmethod
    def for_requests_per_minute(cls, requests_per_minute: int) -> "TokenBucketRateLimiter":
        return cls(capacity=requests_per_minute, refill_per_second=requests_per_minute / 60)

    def acquire(self) -> None:
        while True:
            with self._lock:
                now = time.monotonic()
                elapsed = now - self.updated_at
                self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_per_second)
                self.updated_at = now
                if self.tokens >= 1:
                    self.tokens -= 1
                    return
                wait_seconds = (1 - self.tokens) / self.refill_per_second
            time.sleep(wait_seconds)
