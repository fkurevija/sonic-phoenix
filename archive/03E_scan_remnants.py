"""
=============================================================================
Sonic Phoenix — Phase 3E: Targeted Shazam rescan of leftover remnants
=============================================================================
Status  : UTILITY — rerun after 03D if some files ended up under
          ``UNIDENTIFIED_DIR/Remnants`` and you want one more Shazam attempt.
Purpose : For every MP3 sitting in ``UNIDENTIFIED_DIR/Remnants``, compute a
          quick 1 MiB partial hash, and if the hash is not already a
          "success" in the Shazam results file, send the file to Shazam
          one more time.

Why a partial hash?
-------------------
This script uses only the first megabyte of the file for its hash so that
rescans are fast. It will therefore happily rescan two files with the
same 1 MiB prefix even if the rest of their content differs. For a
canonical dedup-grade hash, use 02A instead.

Dependencies
------------
- shazamio
- ffmpeg on PATH (or FFMPEG_BIN)
=============================================================================
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path

from shazamio import Shazam

import config

REMNANTS_DIR = config.UNIDENTIFIED_DIR / "Remnants"

CONCURRENCY_LIMIT = 2
RETRY_ATTEMPTS = 2
TIMEOUT_SECONDS = 45


def quick_hash(file_path: Path) -> str:
    """Fast partial SHA-256 using the first 1 MiB only."""
    h = hashlib.sha256()
    with open(file_path, "rb") as fh:
        h.update(fh.read(1024 * 1024))
    return h.hexdigest()


async def identify_task(
    shazam: Shazam,
    semaphore: asyncio.Semaphore,
    h: str,
    f: Path,
    results: dict,
) -> None:
    async with semaphore:
        for attempt in range(RETRY_ATTEMPTS):
            try:
                print(f"  [SCAN] {f.name}")
                out = await asyncio.wait_for(
                    shazam.recognize(str(f)), timeout=TIMEOUT_SECONDS
                )
                if "track" in out:
                    track = out["track"]
                    results[h] = {
                        "artist": track.get("subtitle"),
                        "title": track.get("title", "Unknown Title"),
                        "album": "Unknown Album",
                        "success": True,
                    }
                    print(
                        f"  [MATCH] {results[h]['artist']} - {results[h]['title']}"
                    )
                else:
                    results[h] = {"success": False, "error": "No match found"}
                    print(f"  [NO MATCH] {f.name}")
                return
            except Exception as exc:  # noqa: BLE001
                if attempt == RETRY_ATTEMPTS - 1:
                    results[h] = {"success": False, "error": str(exc)}
                    print(f"  [ERROR] {f.name}: {exc}")
                else:
                    await asyncio.sleep(2)


async def scan_remnants() -> None:
    print("--- Phase 3E: Remnants rescan ---")
    config.require_music_root()
    config.ensure_dirs()
    config.ensure_ffmpeg_on_path()

    if not REMNANTS_DIR.exists():
        print(f"Nothing to do — {REMNANTS_DIR} does not exist.")
        return

    results: dict = {}
    if config.SHAZAM_HASH_RESULTS.exists():
        try:
            with open(config.SHAZAM_HASH_RESULTS, "r", encoding="utf-8") as fh:
                results = json.load(fh)
        except json.JSONDecodeError:
            results = {}

    shazam = Shazam()
    semaphore = asyncio.Semaphore(CONCURRENCY_LIMIT)

    files_to_scan: list[tuple[str, Path]] = []
    for f in REMNANTS_DIR.iterdir():
        if not f.is_file() or f.suffix.lower() != ".mp3":
            continue
        h = quick_hash(f)
        if h not in results or not results[h].get("success"):
            files_to_scan.append((h, f))

    if not files_to_scan:
        print("No new remnants to scan.")
        return

    print(f"Rescanning {len(files_to_scan)} remnants...")
    tasks = [identify_task(shazam, semaphore, h, f, results) for h, f in files_to_scan]
    await asyncio.gather(*tasks)

    with open(config.SHAZAM_HASH_RESULTS, "w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=4)
    print(f"\nResults → {config.SHAZAM_HASH_RESULTS}")


if __name__ == "__main__":
    asyncio.run(scan_remnants())
