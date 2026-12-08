from collections import defaultdict, deque
import threading
import time


class SlidingWindowRateLimiter:
    """
    Thread-safe in-memory sliding-window rate limiter keyed by client identifier.

    Limitation:
    State is stored in local process memory for single-worker deployments. Multi-worker
    deployments behind a load balancer require a shared external store (such as Redis)
    to enforce limits globally across workers.
    """

    def __init__(self, max_requests=120, window_seconds=60):
        self.max_requests = max(1, int(max_requests))
        self.window_seconds = max(1, int(window_seconds))
        self._hits = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key):
        """Return (allowed, retry_after_seconds, remaining) for the given key."""
        now = time.monotonic()
        cutoff = now - self.window_seconds

        with self._lock:
            bucket = self._hits.get(key)
            if bucket is not None:
                while bucket and bucket[0] <= cutoff:
                    bucket.popleft()
                if not bucket:
                    del self._hits[key]
                    bucket = None

            if bucket is not None and len(bucket) >= self.max_requests:
                retry_after = max(1, int(bucket[0] + self.window_seconds - now) + 1)
                return False, retry_after, 0

            if bucket is None:
                bucket = deque()
                self._hits[key] = bucket

            bucket.append(now)
            remaining = self.max_requests - len(bucket)
            return True, 0, remaining

    def reset(self):
        with self._lock:
            self._hits.clear()
