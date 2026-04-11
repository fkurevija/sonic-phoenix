"""
=============================================================================
Sonic Phoenix — Phase 1B: Single-file Shazam identification (HISTORICAL)
=============================================================================
Status : HISTORICAL — first experimental Shazam prototype; superseded by
         01C_shazam_by_hash.py and ultimately by 01D_shazam_all_files.py.
Run if : You want a minimal, easy-to-read reference for how shazamio works.
         The canonical pipeline uses 01D instead.

What it does
------------
1. Reads the catalog produced by ``01A_extract_metadata.py`` from
   ``DATA_DIR / metadata_catalog.json``.
2. For every file in the ``untagged_files`` bucket, sends the audio to the
   Shazam recogniser and stores any match under its original file path.
3. Periodically flushes results to ``DATA_DIR / shazam_results.json`` so an
   interrupted run can resume where it left off.

This script is intentionally sequential (no concurrency) so that the
shazamio call flow is obvious. For a real 7,000-track library use 01D,
which runs 20 recognisers in parallel.

Dependencies
------------
- shazamio  (needs Python 3.10–3.12 — see requirements.txt)
=============================================================================
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from shazamio import Shazam

import config

# We write to a dedicated "experimental" file so we don't stomp on the
# canonical results produced by 01D.
SHAZAM_RESULTS_FILE = config.DATA_DIR / "shazam_results.json"


async def identify_tracks() -> None:
    """Identify every untagged file and persist matches as JSON."""
    config.require_music_root()
    config.ensure_dirs()
    config.ensure_ffmpeg_on_path()

    if not config.METADATA_CATALOG.exists():
        print(
            f"[error] {config.METADATA_CATALOG} not found — run "
            f"01A_extract_metadata.py first."
        )
        return

    with open(config.METADATA_CATALOG, "r", encoding="utf-8") as fh:
        catalog = json.load(fh)

    untagged_files = catalog.get("untagged_files", [])
    if not untagged_files:
        print("No untagged files found — everything already has tags.")
        return

    print(f"Identifying {len(untagged_files)} files with Shazam...")
    shazam = Shazam()

    # Resume support: if we've run before, load whatever we already matched
    # and skip those paths.
    results: dict[str, dict] = {}
    if SHAZAM_RESULTS_FILE.exists():
        with open(SHAZAM_RESULTS_FILE, "r", encoding="utf-8") as fh:
            results = json.load(fh)
        print(f"  resumed with {len(results)} previously identified tracks")

    for i, entry in enumerate(untagged_files):
        filepath = entry["path"]
        if filepath in results:
            continue

        print(f"[{i + 1}/{len(untagged_files)}] {Path(filepath).name}")
        try:
            out = await shazam.recognize(filepath)
            if "track" in out:
                track = out["track"]
                results[filepath] = {
                    "artist": track.get("subtitle"),
                    "title": track.get("title"),
                    "genres": track.get("genres", {}).get("primary", "Unknown"),
                }
                print(
                    f"   => {results[filepath]['artist']} - "
                    f"{results[filepath]['title']}"
                )
            else:
                results[filepath] = {
                    "artist": None,
                    "title": None,
                    "error": "No match found",
                }
                print("   => no match")
        except Exception as exc:  # noqa: BLE001
            print(f"   => error: {exc}")

        # Flush every 10 tracks so a Ctrl-C doesn't cost more than 10 lookups.
        if i % 10 == 0:
            with open(SHAZAM_RESULTS_FILE, "w", encoding="utf-8") as fh:
                json.dump(results, fh, indent=4)

    # Final flush.
    with open(SHAZAM_RESULTS_FILE, "w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=4)

    print(f"\nResults → {SHAZAM_RESULTS_FILE}")


if __name__ == "__main__":
    asyncio.run(identify_tracks())
