"""Unit tests for the thread-safe per-host rate limiter and circuit breaker."""
from __future__ import annotations

import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
import sys

sys.path.insert(0, str(ROOT))

import pipeline_utils  # noqa: E402


class TestPerHostRateLimiter(unittest.TestCase):
    """Verify that concurrent threads respect per-host minimum intervals."""

    def setUp(self) -> None:
        # Fresh limiter per test so state doesn't leak.
        self.limiter = pipeline_utils.PerHostRateLimiter()

    def test_single_host_spacing(self) -> None:
        """Two rapid acquires for the same host must be spaced by min_interval."""
        host = "musicbrainz.org"
        min_interval = self.limiter.min_interval(host)

        start = time.monotonic()
        self.limiter.acquire(host)
        self.limiter.acquire(host)
        elapsed = time.monotonic() - start

        # Two acquires should take at least min_interval seconds total.
        self.assertGreaterEqual(elapsed, min_interval * 0.9,
                                f"expected >= {min_interval * 0.9}s, got {elapsed:.3f}s")

    def test_concurrent_threads_respect_interval(self) -> None:
        """8 concurrent threads hitting the same host must serialize with spacing."""
        host = "musicbrainz.org"
        min_interval = self.limiter.min_interval(host)
        n_threads = 8

        start_times: list[float] = []
        lock = threading.Lock()

        def worker() -> None:
            self.limiter.acquire(host)
            with lock:
                start_times.append(time.monotonic())

        with ThreadPoolExecutor(max_workers=n_threads) as pool:
            futures = [pool.submit(worker) for _ in range(n_threads)]
            for f in as_completed(futures):
                f.result()

        start_times.sort()
        # Consecutive start times must be >= min_interval apart.
        for i in range(1, len(start_times)):
            gap = start_times[i] - start_times[i - 1]
            self.assertGreaterEqual(gap, min_interval * 0.9,
                                    f"gap {gap:.3f}s < {min_interval * 0.9}s between "
                                    f"starts {i-1} and {i}")

    def test_different_hosts_independent(self) -> None:
        """Acquires for different hosts should not block each other."""
        host_a = "musicbrainz.org"
        host_b = "lrclib.net"

        start_a = time.monotonic()
        self.limiter.acquire(host_a)
        self.limiter.acquire(host_b)  # different host — should not wait
        elapsed = time.monotonic() - start_a

        # Both acquires should complete nearly instantly (no cross-host blocking).
        self.assertLess(elapsed, 0.5,
                        f"cross-host acquire took {elapsed:.3f}s — hosts should be independent")

    def test_circuit_breaker_trips_on_503(self) -> None:
        """Recording a 503 should trip the circuit and block subsequent acquires."""
        host = "musicbrainz.org"

        self.limiter.acquire(host)
        self.limiter.record_response(host, 503)

        # Next acquire should block because the circuit is open.
        start = time.monotonic()
        self.limiter.acquire(host)
        elapsed = time.monotonic() - start

        # Should wait at least ~30s (default backoff).
        self.assertGreaterEqual(elapsed, 25.0,
                                f"circuit breaker didn't block: {elapsed:.3f}s")

    def test_circuit_breaker_trips_on_429(self) -> None:
        """Recording a 429 should also trip the circuit."""
        host = "api.acoustid.org"

        self.limiter.acquire(host)
        self.limiter.record_response(host, 429)

        start = time.monotonic()
        self.limiter.acquire(host)
        elapsed = time.monotonic() - start

        self.assertGreaterEqual(elapsed, 25.0,
                                f"429 circuit breaker didn't block: {elapsed:.3f}s")

    def test_retry_after_header_extends_backoff(self) -> None:
        """Retry-After header should extend the circuit backoff."""
        host = "musicbrainz.org"

        self.limiter.acquire(host)
        self.limiter.record_response(host, 503, retry_after=10.0)

        start = time.monotonic()
        self.limiter.acquire(host)
        elapsed = time.monotonic() - start

        # Should wait at least ~10s (Retry-After value).
        self.assertGreaterEqual(elapsed, 8.0,
                                f"Retry-After not honored: {elapsed:.3f}s")

    def test_success_clears_circuit(self) -> None:
        """A successful response should clear the circuit breaker."""
        host = "musicbrainz.org"

        self.limiter.acquire(host)
        self.limiter.record_response(host, 503)
        self.limiter.record_success(host)

        # Circuit should be cleared — next acquire should not wait for the 30s backoff.
        start = time.monotonic()
        self.limiter.acquire(host)
        elapsed = time.monotonic() - start

        self.assertLess(elapsed, 5.0,
                        f"success did not clear circuit: {elapsed:.3f}s")

    def test_global_singleton_is_thread_safe(self) -> None:
        """The global _rate_limiter singleton should work across threads."""
        host = "musicbrainz.org"
        n_threads = 6

        start_times: list[float] = []
        lock = threading.Lock()

        def worker() -> None:
            pipeline_utils._rate_limiter.acquire(host)
            with lock:
                start_times.append(time.monotonic())

        with ThreadPoolExecutor(max_workers=n_threads) as pool:
            futures = [pool.submit(worker) for _ in range(n_threads)]
            for f in as_completed(futures):
                f.result()

        start_times.sort()
        min_interval = pipeline_utils._rate_limiter.min_interval(host)
        for i in range(1, len(start_times)):
            gap = start_times[i] - start_times[i - 1]
            self.assertGreaterEqual(gap, min_interval * 0.9,
                                    f"global limiter gap {gap:.3f}s < {min_interval * 0.9}s")


if __name__ == "__main__":
    unittest.main()