"""
=============================================================================
Sonic Phoenix — Phase 2A: SHA-256 catalog + duplicate detection
=============================================================================
Status  : CANONICAL — the recommended entry point for Phase 2.
Purpose : Walk the library, compute a SHA-256 hash for every audio file, and
          write a JSON catalog that groups identical content together.

Why SHA-256?
------------
Two files are treated as duplicates if and only if their bytes match. This
is stricter than (and independent of) tag comparison — we do NOT treat
files as duplicates just because they share an artist/title pair. Bit-level
deduplication is the safest form of dedup for a music collection because it
never conflates different rips of the same song (e.g. 128 kbps vs 320 kbps)
that happen to share metadata.

Output schema
-------------
``config.HASH_CATALOG`` (default: ``<MUSIC_ROOT>/.data/catalog.json``)::

    {
      "files": [
        {
          "path": "<absolute path>",
          "name": "<basename>",
          "size": <bytes>,
          "suffix": ".mp3",
          "hash": "<sha256 hex>"
        },
        ...
      ],
      "hashes": {
        "<sha256 hex>": ["<path1>", "<path2>", ...]
      }
    }

Any hash whose path list is longer than 1 is a duplicate group. Phase 3
uses this map to flow one Shazam match to all N copies in a group.

Safety
------
This script never moves or deletes files. Duplicate handling happens in
later phases; at worst the staging folder ``DUPLICATES_STAGING`` is used
as a quarantine area.
=============================================================================
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import config
import pipeline_utils

_LOG = pipeline_utils.configure_logging("catalog")


def get_file_hash(filepath: Path, blocksize: int = 65536) -> str | None:
    """Return the SHA-256 hex digest of ``filepath``, or ``None`` on I/O error.

    Reads in 64 KiB chunks so hashing a 1 GB FLAC doesn't balloon memory.
    A broken read returns ``None`` rather than raising so one unreadable
    file never aborts the whole scan.
    """
    hasher = hashlib.sha256()
    try:
        with open(filepath, "rb") as fh:
            while True:
                buf = fh.read(blocksize)
                if not buf:
                    break
                hasher.update(buf)
        return hasher.hexdigest()
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] could not hash {filepath}: {exc}")
        return None


def catalog_files() -> None:
    """Build the catalog JSON and write it to ``config.HASH_CATALOG``."""
    print("--- Phase 2A: SHA-256 catalog ---")
    config.require_music_root()
    config.ensure_dirs()

    catalog: dict = {"files": [], "hashes": {}}
    hash_cache = pipeline_utils.read_json(config.HASH_TIMESTAMPS, {})
    log = pipeline_utils.configure_logging("catalog")
    total_scanned = 0
    duplicate_candidates = 0

    for root, dirs, files in os.walk(config.MUSIC_ROOT):
        # Prune in place to skip pipeline working dirs.
        dirs[:] = [d for d in dirs if d not in config.SKIP_DIRNAMES]

        for file in files:
            path = Path(root) / file
            if path.suffix.lower() not in config.AUDIO_EXTENSIONS:
                continue

            total_scanned += 1
            st = path.stat()
            cached = hash_cache.get(str(path))
            fresh = (
                isinstance(cached, dict)
                and cached.get("mtime_ns") == st.st_mtime_ns
                and cached.get("size") == st.st_size
                and cached.get("hash")
            )

            file_info: dict = {
                "path": str(path),
                "name": path.name,
                "size": st.st_size,
                "suffix": path.suffix.lower(),
            }

            file_hash = cached["hash"] if fresh else get_file_hash(path)
            if file_hash:
                hash_cache[str(path)] = {
                    "mtime_ns": st.st_mtime_ns,
                    "size": st.st_size,
                    "hash": file_hash,
                }
                file_info["hash"] = file_hash
                bucket = catalog["hashes"].setdefault(file_hash, [])
                if bucket:
                    duplicate_candidates += 1
                bucket.append(str(path))

            catalog["files"].append(file_info)

            if total_scanned % 100 == 0:
                print(f"  hashed {total_scanned} files...")

    print(f"\nScan complete: {total_scanned} files total")
    print(f"  duplicate copies (same hash): {duplicate_candidates}")

    pipeline_utils.atomic_write_json(config.HASH_CATALOG, catalog)
    pipeline_utils.atomic_write_json(config.HASH_TIMESTAMPS, hash_cache)
    log.info("Catalog written to %s", config.HASH_CATALOG)


if __name__ == "__main__":
    catalog_files()
