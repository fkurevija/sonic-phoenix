"""Shared utilities: atomic JSON, network caches, logging, confirm guard."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import sys
import tempfile
import urllib.request
from pathlib import Path

import config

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
    atomic_write_text(cache, raw.decode("latin-1"))
    return raw


def require_confirm(script: str) -> None:
    if "--confirm" in sys.argv or os.environ.get("SONIC_PHOENIX_CONFIRM") == "1":
        return
    raise SystemExit(
        f"Refusing to run {script}: it is destructive. "
        "Re-run with --confirm or set SONIC_PHOENIX_CONFIRM=1."
    )
