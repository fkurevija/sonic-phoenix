"""
=============================================================================
Sonic Phoenix — Phase 1D: High-concurrency mass Shazam identification
=============================================================================
Status   : CANONICAL — this is the recommended entry point for Phase 1.
Purpose  : Walk every audio file under ``MUSIC_ROOT`` and ask Shazam to
           identify it, producing the ground-truth catalog that every
           downstream phase relies on.

Why this exists
---------------
Real music collections are full of unreliable metadata. Tag frames say things
like ``Artist: 01`` and ``Album: Unknown``, or they're simply empty. Instead
of trusting local metadata, this script feeds the raw audio of every file to
Shazam's acoustic recogniser and records whatever Shazam thinks the track
actually is. The resulting JSON is the single source of truth for Phase 3
sorting and Phase 4 enrichment.

How it works
------------
1. Walks ``MUSIC_ROOT`` with pipeline-safe skip rules (see ``config.SKIP_DIRNAMES``).
2. Skips files whose path is already present in the results file — this is
   what makes the script resumable; you can Ctrl-C and re-run any time.
3. Dispatches lookups via an ``asyncio.Semaphore`` limited to
   ``config.SHAZAM_CONCURRENCY`` simultaneous calls. 20 is the default; drop
   it in your ``.env`` if you get rate limited.
4. Flushes the results JSON to disk every 100 files so an interrupted run
   loses at most ~100 lookups.

Output
------
``config.SHAZAM_RESULTS`` — a JSON dict keyed by absolute file path, where
each value is::

    {
        "artist": "Daft Punk",
        "title":  "One More Time",
        "genres": "Dance",
        "success": true
    }

Files with no match land with ``success: false`` and an ``error`` field so
Phase 3 can route them to ``UNIDENTIFIED_DIR`` instead of dropping them.

Dependencies
------------
- shazamio  (Python 3.10–3.12)
- ffmpeg on PATH (or ``FFMPEG_BIN`` set in .env)
=============================================================================
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path

from shazamio import Shazam

import config
import pipeline_utils

_LOG = pipeline_utils.configure_logging("shazam")


def _acoustid_fallback(filepath: Path) -> dict | None:
    """Best-effort AcoustID/MusicBrainz lookup when Shazam finds no match.

    Requires ``ACOUSTID_API_KEY`` and the ``fpcalc`` binary. Any failure here
    is non-fatal: a Shazam failure is preserved when the fallback is unavailable.
    """
    if not config.ACOUSTID_API_KEY:
        return None
    try:
        import acoustid
    except ImportError:
        _LOG.warning("AcoustID fallback requested but pyacoustid is not installed")
        return None

    try:
        duration, fingerprint = acoustid.fingerprint_file(str(filepath))
        response = acoustid.lookup(
            config.ACOUSTID_API_KEY,
            fingerprint,
            duration,
            meta=["recordings", "releases", "artists"],
        )
        results = response.get("results") or []
        if not results:
            return None
        best = max(results, key=lambda r: r.get("score", 0) or 0)
        recordings = best.get("recordings") or []
        if not recordings:
            return None
        rec = recordings[0]
        artists = rec.get("artists") or []
        artist = artists[0].get("name") if artists else None
        title = rec.get("title")
        if not artist or not title:
            return None
        releases = rec.get("releases") or []
        album = releases[0].get("title") if releases else None
        return {
            "artist": artist,
            "title": title,
            "album": album,
            "genres": "Unknown",
            "success": True,
            "source": "acoustid",
            "attempted_at": time.time(),
        }
    except Exception as exc:  # noqa: BLE001 — fallback must never break the phase
        _LOG.warning("AcoustID fallback failed for %s: %s", filepath.name, exc)
        return None


def _retry_due(entry: dict) -> bool:
    """A failed lookup becomes eligible again after the configured cooldown."""
    if entry.get("success"):
        return False
    attempted = entry.get("attempted_at", 0)
    return time.time() - attempted >= config.SHAZAM_RETRY_COOLDOWN_SECONDS


async def _shazam_recognize(shazam, key: str):
    """Recognise one file with retry/backoff and a file-backed circuit breaker."""
    breaker = pipeline_utils.CircuitBreaker("shazam")
    last = None
    for attempt in range(config.NETWORK_RETRY_ATTEMPTS):
        breaker.check()
        try:
            out = await shazam.recognize(key)
            breaker.success()
            return out
        except Exception as exc:  # noqa: BLE001
            breaker.failure()
            last = exc
            if attempt < 2:
                await asyncio.sleep(min(config.NETWORK_TIMEOUT_SECONDS, 2 ** attempt))
    raise last


async def identify_file(
    shazam: Shazam,
    semaphore: asyncio.Semaphore,
    filepath: Path,
    results: dict,
) -> None:
    """Identify one audio file and write the result into ``results``.

    This is deliberately side-effecty on the shared ``results`` dict so the
    outer driver can flush a single authoritative snapshot to disk between
    chunks — the alternative (collecting return values) doubles the memory
    footprint for a 7k-track library.
    """
    key = str(filepath)
    if key in results and not _retry_due(results[key]):
        # Already handled (or recently failed) — skip the network call.
        return

    async with semaphore:
        try:
            # shazamio uploads only a short audio fingerprint, not the
            # whole file, so bandwidth cost is small even over cellular.
            out = await _shazam_recognize(shazam, key)

            if "track" in out:
                track = out["track"]
                results[key] = {
                    "artist": track.get("subtitle"),
                    "title": track.get("title"),
                    "genres": track.get("genres", {}).get("primary", "Unknown"),
                    "success": True,
                    "attempted_at": time.time(),
                }
                print(
                    f"MATCH: {results[key]['artist']} - {results[key]['title']}"
                )
            else:
                fallback = await asyncio.to_thread(_acoustid_fallback, filepath)
                if fallback:
                    results[key] = fallback
                    print(
                        f"ACOUSTID MATCH: {fallback['artist']} - {fallback['title']}"
                    )
                else:
                    results[key] = {
                        "artist": None,
                        "title": None,
                        "success": False,
                        "error": "No match found",
                        "attempted_at": time.time(),
                    }
                    print(f"NO MATCH: {filepath.name}")
        except Exception as exc:  # noqa: BLE001
            # Persist a timestamped failure so transient errors are retried
            # only after the cooldown instead of on every single run.
            fallback = await asyncio.to_thread(_acoustid_fallback, filepath)
            if fallback:
                results[key] = fallback
                print(
                    f"ACOUSTID MATCH: {fallback['artist']} - {fallback['title']}"
                )
            else:
                results[key] = {
                    "artist": None,
                    "title": None,
                    "success": False,
                    "error": str(exc),
                    "attempted_at": time.time(),
                }
                print(f"ERROR {filepath.name}: {exc}")


async def run_mass_identification() -> None:
    """Top-level driver. Walks the library, runs workers, writes results."""
    config.require_music_root()
    config.ensure_dirs()
    config.ensure_ffmpeg_on_path()

    # ---- Resume support --------------------------------------------------
    results: dict = {}
    if config.SHAZAM_RESULTS.exists():
        try:
            with open(config.SHAZAM_RESULTS, "r", encoding="utf-8") as fh:
                results = json.load(fh)
            print(f"Resuming with {len(results)} existing matches.")
        except json.JSONDecodeError:
            # Corrupt state file. Don't silently overwrite the user's data —
            # recommend running 05A_repair_json.py.
            print(
                f"[warn] {config.SHAZAM_RESULTS} is not valid JSON. "
                f"Run 05A_repair_json.py or move the file aside."
            )
            return

    shazam = Shazam()
    current_concurrency = config.SHAZAM_CONCURRENCY

    # ---- Enumerate audio files under MUSIC_ROOT --------------------------
    all_files: list[Path] = []
    print(f"Scanning {config.MUSIC_ROOT}...")
    for root, dirs, files in os.walk(config.MUSIC_ROOT):
        # Prune working directories so we never try to Shazam our own
        # staging folders, venvs, etc.
        dirs[:] = [d for d in dirs if d not in config.SKIP_DIRNAMES]

        for file in files:
            path = Path(root) / file
            if path.suffix.lower() not in config.AUDIO_EXTENSIONS:
                continue
            existing = results.get(str(path))
            if existing and not _retry_due(existing):
                continue
            all_files.append(path)

    if not all_files:
        print("Nothing new to identify — results already up to date.")
        return

    print(
        f"Starting identification: {len(all_files)} files @ "
        f"initial concurrency {current_concurrency}"
    )

    # ---- Process in chunks so we get periodic state flushes --------------
    chunk_size = 100
    for i in range(0, len(all_files), chunk_size):
        chunk = all_files[i : i + chunk_size]
        semaphore = asyncio.Semaphore(current_concurrency)
        tasks = [identify_file(shazam, semaphore, f, results) for f in chunk]
        await asyncio.gather(*tasks)

        # Snapshot after every chunk so a Ctrl-C between chunks loses at
        # most ``chunk_size`` files worth of lookups.
        with pipeline_utils.file_lock("shazam_results"):
            pipeline_utils.atomic_write_json(config.SHAZAM_RESULTS, results)

        failures = sum(1 for f in chunk if not results.get(str(f), {}).get("success"))
        rate = failures / len(chunk) if chunk else 0.0
        if rate > 0.10:
            current_concurrency = max(1, current_concurrency - 1)
        elif rate < 0.02:
            current_concurrency = min(config.SHAZAM_MAX_CONCURRENCY, current_concurrency + 1)
        pipeline_utils.log_event(
            "shazam_chunk", chunk=i // chunk_size + 1, files=len(chunk),
            failures=failures, concurrency=current_concurrency,
        )

        done = min(i + chunk_size, len(all_files))
        print(f"Progress: {done}/{len(all_files)} @ concurrency {current_concurrency}")

    print(f"\nDone. Results → {config.SHAZAM_RESULTS}")


if __name__ == "__main__":
    asyncio.run(run_mass_identification())
