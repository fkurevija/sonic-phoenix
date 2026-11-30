"""
=============================================================================
Sonic Phoenix — Phase 4D: Lyrics-only fetch via Lyrics.ovh (HISTORICAL)
=============================================================================
Status : HISTORICAL — single-purpose Lyrics.ovh wrapper from the early
         enrichment iterations. Superseded by 04I_polish_and_enrich_v6.py
         which uses LrcLib (better catalogue, supports synced lyrics).
Run if : You want a no-dependency reference for how the Lyrics.ovh API
         was wired up. For real enrichment runs, use 04I.

What it does
------------
Walks every audio file under ``SORTED_ROOT``, reads ``(artist, title)``
from tags (or falls back to ``<Lang>/<Artist>/<Title>`` filesystem
convention), and saves any returned lyrics to a sidecar ``.txt`` next
to the audio file.

Notes
-----
- Lyrics.ovh has no rate-limit headers, so we self-throttle 1s per call.
- Existing ``.txt`` files are treated as "already done" and skipped.
- Failures are NOT memoized; if you rerun, the script will re-attempt
  every miss. That is fine for a one-off but expensive on big libraries.
=============================================================================
"""

from __future__ import annotations

import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path

from mutagen.easymp4 import EasyMP4
from mutagen.flac import FLAC
from mutagen.mp3 import MP3

import config

LYRICS_OVH_URL = "https://api.lyrics.ovh/v1"


def get_metadata(file_path: Path) -> tuple[str | None, str | None]:
    """Return ``(artist, title)`` from tags, or ``(None, None)`` on failure."""
    try:
        ext = file_path.suffix.lower()
        if ext == ".mp3":
            audio = MP3(file_path)
            return (
                str(audio.get("TPE1", [""])[0]),
                str(audio.get("TIT2", [""])[0]),
            )
        if ext == ".flac":
            audio = FLAC(file_path)
            return (
                (audio.get("artist") or [""])[0],
                (audio.get("title") or [""])[0],
            )
        if ext == ".m4a":
            audio = EasyMP4(file_path)
            return (
                (audio.get("artist") or [""])[0],
                (audio.get("title") or [""])[0],
            )
    except Exception:  # noqa: BLE001
        pass
    return None, None


def fetch_lyrics(artist: str, title: str) -> str | None:
    """Fetch lyrics from Lyrics.ovh, returning ``None`` on any failure."""
    try:
        url = (
            f"{LYRICS_OVH_URL}/"
            f"{urllib.parse.quote(artist)}/{urllib.parse.quote(title)}"
        )
        with urllib.request.urlopen(
            url, timeout=config.NETWORK_TIMEOUT_SECONDS
        ) as response:
            data = json.loads(response.read().decode())
        return data.get("lyrics") or None
    except Exception:  # noqa: BLE001
        return None


def run_lyricist() -> None:
    print("--- Phase 4D: Lyrics.ovh sweep ---")
    config.require_music_root()

    if not config.SORTED_ROOT.exists():
        print(f"[error] {config.SORTED_ROOT} does not exist.")
        return

    stats = {"success": 0, "failed": 0, "skipped": 0}

    for root, dirs, files in os.walk(config.SORTED_ROOT):
        dirs[:] = [d for d in dirs if d not in config.SKIP_DIRNAMES]
        for file in files:
            file_path = Path(root) / file
            if file_path.suffix.lower() not in {".mp3", ".flac", ".m4a"}:
                continue

            lyric_file = file_path.with_suffix(".txt")
            if lyric_file.exists():
                stats["skipped"] += 1
                continue

            artist, title = get_metadata(file_path)
            if not artist or not title:
                # Fallback: assume <Lang>/<Artist>/<Title> layout.
                title = file_path.stem
                artist = file_path.parent.parent.name

            if not artist or not title:
                continue

            print(f"[SEARCH] {artist} - {title}")
            lyrics = fetch_lyrics(artist, title)
            if lyrics:
                try:
                    lyric_file.write_text(lyrics, encoding="utf-8")
                    stats["success"] += 1
                    print(f"  [FOUND] {lyric_file.name}")
                except Exception as exc:  # noqa: BLE001
                    print(f"  [ERROR] {exc}")
            else:
                stats["failed"] += 1
                print("  [NOT FOUND]")

            time.sleep(1)  # be polite to a free API

    print("\n--- Lyricist sweep complete ---")
    print(f"  found      : {stats['success']}")
    print(f"  not found  : {stats['failed']}")
    print(f"  already had: {stats['skipped']}")


if __name__ == "__main__":
    run_lyricist()
