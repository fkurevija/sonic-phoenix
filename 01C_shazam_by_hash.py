"""
=============================================================================
Sonic Phoenix — Phase 1C: Hash-cached Shazam identification (HISTORICAL)
=============================================================================
Status : HISTORICAL — the "scaling" prototype; superseded by
         01D_shazam_all_files.py which runs at much higher concurrency.
Run if : You want to identify a deduplicated catalog where identical audio
         appears in multiple locations. Since the catalog keys by SHA-256,
         the same recording is only sent to Shazam once.

What it does
------------
1. Reads the SHA-256 catalog produced by ``02A_catalog_music.py`` from
   ``DATA_DIR / catalog.json`` — which maps each unique content hash to the
   list of file paths carrying that hash.
2. For every UNIQUE hash, picks one representative path and asks Shazam to
   identify it.
3. Stores the result keyed by hash in
   ``DATA_DIR / shazam_hash_results.json`` so Phase 3 can fan the match
   back out to every duplicate copy without re-querying.

This is the first script that introduced:
- ``asyncio.Semaphore`` based concurrency control
- Retry with backoff
- Portable FFmpeg PATH injection (needed on Windows without a system
  ffmpeg install)

Dependencies
------------
- shazamio
- ffmpeg on PATH (or FFMPEG_BIN pointing at a portable build)
=============================================================================
"""

from __future__ import annotations

import asyncio
import json
import logging
import shutil
from pathlib import Path

from shazamio import Shazam

import config

# Inject the portable ffmpeg (if the user dropped one in the configured
# location) so shazamio's subprocess decoder can find it.
config.ensure_ffmpeg_on_path()

# Retry / pacing knobs. We use tighter limits than 01D here because the
# whole point of this script was to chase flaky files that 01D skipped —
# high concurrency made the long tail worse.
CONCURRENCY_LIMIT = 2
RETRY_ATTEMPTS = 3
TIMEOUT_SECONDS = 60

# pydub chatters a lot at WARNING level when it falls back to ffmpeg. Quiet
# it so our own progress prints stay readable.
logging.getLogger("pydub").setLevel(logging.ERROR)

# ---------------------------------------------------------------------------
# Shared state used by the async workers
# ---------------------------------------------------------------------------
save_lock = asyncio.Lock()
completed_count = 0
total_to_process = 0


async def save_results(results: dict) -> None:
    """Serialise results to disk under a lock so concurrent workers don't
    corrupt the file with overlapping writes."""
    async with save_lock:
        with open(config.SHAZAM_HASH_RESULTS, "w", encoding="utf-8") as fh:
            json.dump(results, fh, indent=4)


async def identify_hash(
    shazam: Shazam,
    semaphore: asyncio.Semaphore,
    file_hash: str,
    filepath: Path,
    results: dict,
) -> None:
    """Identify one representative file for a given SHA-256 hash."""
    global completed_count

    async with semaphore:
        for attempt in range(RETRY_ATTEMPTS):
            try:
                print(f"  [START] {filepath.name}", flush=True)
                out = await asyncio.wait_for(
                    shazam.recognize(str(filepath)), timeout=TIMEOUT_SECONDS
                )

                if "track" in out:
                    track = out["track"]
                    results[file_hash] = {
                        "artist": track.get("subtitle"),
                        "title": track.get("title", "Unknown Title"),
                        "success": True,
                    }
                    print(
                        f"  [MATCH] {results[file_hash]['artist']} - "
                        f"{results[file_hash]['title']}",
                        flush=True,
                    )
                else:
                    results[file_hash] = {
                        "artist": None,
                        "title": None,
                        "success": False,
                        "error": "No match found",
                    }
                    print(f"  [NO MATCH] {filepath.name}", flush=True)

                await save_results(results)
                completed_count += 1
                percent = (completed_count / total_to_process) * 100
                print(
                    f">>> PROGRESS: [{completed_count}/{total_to_process}] "
                    f"{percent:.1f}%",
                    flush=True,
                )
                return

            except asyncio.TimeoutError:
                # A single timeout burns the whole retry budget — we don't
                # want to wait three minutes on one broken file.
                print(f"  [TIMEOUT] {filepath.name}", flush=True)
                results[file_hash] = {
                    "artist": None,
                    "title": None,
                    "success": False,
                    "error": "Timeout",
                }
                await save_results(results)
                completed_count += 1
                return
            except Exception as exc:  # noqa: BLE001
                if attempt < RETRY_ATTEMPTS - 1:
                    print(
                        f"  [RETRY] {file_hash[:8]} ({exc})",
                        flush=True,
                    )
                    await asyncio.sleep(3)
                else:
                    print(
                        f"  [ERROR] {file_hash[:8]} gave up: {exc}",
                        flush=True,
                    )
                    results[file_hash] = {
                        "artist": None,
                        "title": None,
                        "success": False,
                        "error": str(exc),
                    }
                    await save_results(results)
                    completed_count += 1
                    return


async def run_optimized_identification() -> None:
    """Top-level driver — loads catalog, fans out workers, gathers results."""
    global total_to_process, completed_count

    config.require_music_root()
    config.ensure_dirs()

    if not config.HASH_CATALOG.exists():
        print(
            f"[error] {config.HASH_CATALOG} not found — run "
            f"02A_catalog_music.py first.",
            flush=True,
        )
        return

    # Verify ffmpeg is actually resolvable — shazamio will fail cryptically
    # without it.
    ffmpeg_path = shutil.which("ffmpeg")
    if ffmpeg_path:
        print(f"Using ffmpeg: {ffmpeg_path}", flush=True)
    else:
        print(
            "[error] ffmpeg not on PATH. Install it or set FFMPEG_BIN in "
            "your .env file.",
            flush=True,
        )
        return

    print(f"Loading catalog from {config.HASH_CATALOG}...", flush=True)
    with open(config.HASH_CATALOG, "r", encoding="utf-8") as fh:
        catalog = json.load(fh)

    hashes = catalog.get("hashes", {})
    unique_hashes = list(hashes.keys())
    total_to_process = len(unique_hashes)

    # Resume support.
    results: dict = {}
    if config.SHAZAM_HASH_RESULTS.exists():
        try:
            with open(config.SHAZAM_HASH_RESULTS, "r", encoding="utf-8") as fh:
                results = json.load(fh)
            completed_count = len(results)
            print(
                f"Resuming: {completed_count} hashes already identified.",
                flush=True,
            )
        except json.JSONDecodeError:
            # Corrupt state file → start fresh. 05A_repair_json.py can
            # attempt to salvage a damaged results file.
            pass

    shazam = Shazam()
    semaphore = asyncio.Semaphore(CONCURRENCY_LIMIT)

    # Build the worklist of (hash, representative_path) tuples.
    to_identify: list[tuple[str, Path]] = []
    for h in unique_hashes:
        if h in results:
            continue
        paths = hashes[h]
        if paths:
            to_identify.append((h, Path(paths[0])))

    if not to_identify:
        print("All hashes already identified.", flush=True)
        return

    print(f"Starting: {len(to_identify)} unique hashes remaining.", flush=True)

    # Chunk the worklist so we don't create thousands of coroutines at once.
    for i in range(0, len(to_identify), CONCURRENCY_LIMIT):
        chunk = to_identify[i : i + CONCURRENCY_LIMIT]
        tasks = [
            identify_hash(shazam, semaphore, h, p, results) for h, p in chunk
        ]
        await asyncio.gather(*tasks)

    print(f"\nDone. Results → {config.SHAZAM_HASH_RESULTS}", flush=True)


if __name__ == "__main__":
    try:
        asyncio.run(run_optimized_identification())
    except KeyboardInterrupt:
        print(
            f"\nStopped. Progress saved: "
            f"{completed_count}/{total_to_process}",
            flush=True,
        )
