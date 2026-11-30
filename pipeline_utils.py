"""Shared utilities: atomic JSON, network caches, logging, confirm guard."""
from __future__ import annotations

import contextlib
import datetime
import hashlib
import json
import logging
import os
import random
import sys
import tempfile
import threading
import time
import urllib.request
from collections import Counter
from pathlib import Path

import config

try:  # POSIX
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None  # type: ignore[assignment]
try:  # Windows
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None  # type: ignore[assignment]

_FALLBACK_LOCKS: dict[str, threading.Lock] = {}

_LOG_CONFIGURED = False


def configure_logging(name: str = "sonic_phoenix") -> logging.Logger:
    global _LOG_CONFIGURED
    if not _LOG_CONFIGURED:
        log_dir = config.DATA_DIR / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s %(message)s",
            handlers=[
                logging.StreamHandler(),
                logging.FileHandler(log_dir / "pipeline.log", encoding="utf-8"),
            ],
        )
        _LOG_CONFIGURED = True
    return logging.getLogger(name)


def atomic_write_text(path: Path, text: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def atomic_write_json(path: Path, obj) -> None:
    atomic_write_text(path, json.dumps(obj, indent=4))


def read_json(path: Path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def _cache_path(key: str, suffix: str) -> Path:
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
    cache_dir = getattr(config, "NETWORK_CACHE_DIR", config.DATA_DIR / "network_cache")
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / (digest + suffix)


def urlopen_json_cached(req, timeout=None):
    key = getattr(req, "full_url", str(req))
    cache = _cache_path(key, ".json")
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    with urllib.request.urlopen(req, timeout=timeout) as response:
        raw = response.read().decode("utf-8", errors="replace")
    atomic_write_text(cache, raw)
    return json.loads(raw)


def urlopen_bytes_cached(req, timeout=None) -> bytes:
    key = getattr(req, "full_url", str(req))
    cache = _cache_path(key, ".bin")
    if cache.exists():
        return cache.read_bytes()
    with urllib.request.urlopen(req, timeout=timeout) as response:
        raw = response.read()
    atomic_write_bytes(cache, raw)
    return raw


def require_confirm(script: str) -> None:
    if "--confirm" in sys.argv or os.environ.get("SONIC_PHOENIX_CONFIRM") == "1":
        return
    raise SystemExit(
        f"Refusing to run {script}: it is destructive. "
        "Re-run with --confirm or set SONIC_PHOENIX_CONFIRM=1."
    )


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


@contextlib.contextmanager
def file_lock(name: str, timeout: float = 30.0):
    """Cross-process advisory lock for a named state file (POSIX/Windows)."""
    lock_dir = config.DATA_DIR / "locks"
    lock_dir.mkdir(parents=True, exist_ok=True)
    path = lock_dir / f"{name}.lock"
    deadline = time.monotonic() + timeout
    with open(path, "a+", encoding="utf-8") as fh:
        if fcntl is not None:
            while True:
                try:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(f"timed out acquiring lock: {name}")
                    time.sleep(0.1)
            try:
                yield
            finally:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        elif msvcrt is not None:
            # Windows locks one byte; the file must be non-empty first.
            if os.fstat(fh.fileno()).st_size == 0:
                fh.write("0")
                fh.flush()
            while True:
                try:
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(f"timed out acquiring lock: {name}")
                    time.sleep(0.1)
            try:
                yield
            finally:
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:  # no OS-level file lock: last-resort in-process guard
            guard = _FALLBACK_LOCKS.setdefault(name, threading.Lock())
            while not guard.acquire(blocking=False):
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"timed out acquiring lock: {name}")
                time.sleep(0.1)
            try:
                yield
            finally:
                guard.release()


_REDACT_KEYS = ("key", "token", "secret", "password", "authorization")


def _redact(obj):
    if isinstance(obj, dict):
        return {
            k: ("[REDACTED]" if any(s in str(k).lower() for s in _REDACT_KEYS) else _redact(v))
            for k, v in obj.items()
        }
    if isinstance(obj, (list, tuple)):
        return [_redact(v) for v in obj]
    return obj


def log_event(event: str, **fields) -> None:
    """Append a structured JSONL event with timestamp and secret redaction."""
    record = {
        "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "event": event,
        **_redact(fields),
    }
    path = config.DATA_DIR / "events.jsonl"
    with file_lock("events"):
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def retry_with_backoff(fn, *, attempts: int | None = None, base_delay: float = 1.0,
                       max_delay: float = 30.0):
    """Call fn with exponential backoff + jitter on any exception."""
    attempts = config.NETWORK_RETRY_ATTEMPTS if attempts is None else attempts
    last = None
    for attempt in range(1, max(1, attempts) + 1):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            last = exc
            if attempt >= attempts:
                break
            delay = min(max_delay, base_delay * (2 ** (attempt - 1)))
            delay *= 0.75 + random.random() * 0.5
            time.sleep(delay)
    raise last


class CircuitBreaker:
    """Small file-backed circuit breaker for one external service."""

    def __init__(self, name: str, threshold: int | None = None,
                 cooldown: float | None = None):
        self.name = name
        self.threshold = config.CIRCUIT_BREAKER_THRESHOLD if threshold is None else threshold
        self.cooldown = config.CIRCUIT_BREAKER_COOLDOWN_SECONDS if cooldown is None else cooldown
        self.path = config.DATA_DIR / "circuits" / f"{name}.json"

    def state(self) -> dict:
        return read_json(self.path, {"failures": 0, "opened_at": 0.0})

    def _write(self, state: dict) -> None:
        atomic_write_json(self.path, state)

    def check(self) -> None:
        state = self.state()
        opened = state.get("opened_at", 0.0)
        if opened and time.time() - opened < self.cooldown:
            raise RuntimeError(f"circuit open for {self.name}; retry after cooldown")
        if opened:
            self._write({"failures": 0, "opened_at": 0.0})

    def success(self) -> None:
        self._write({"failures": 0, "opened_at": 0.0})

    def failure(self) -> None:
        state = self.state()
        failures = int(state.get("failures", 0)) + 1
        opened = time.time() if failures >= self.threshold else 0.0
        self._write({"failures": failures, "opened_at": opened})


def metrics_summary() -> dict:
    path = config.DATA_DIR / "events.jsonl"
    counts = Counter()
    failures = 0
    if path.exists():
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            counts[rec.get("event", "unknown")] += 1
            if rec.get("status") in ("failed", "error") or rec.get("success") is False:
                failures += 1
    return {
        "events": dict(counts.most_common()),
        "failures": failures,
        "total_events": sum(counts.values()),
    }
