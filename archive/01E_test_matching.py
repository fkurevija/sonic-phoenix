"""
=============================================================================
Sonic Phoenix — Phase 1E: Spotify match diagnostic (HISTORICAL)
=============================================================================
Status : HISTORICAL — sanity-check utility for Phase 6.
Run if : You want to verify Spotify search accuracy against a small random
         sample of your sorted library BEFORE kicking off a full sync.

Note on placement
-----------------
This script is numbered Phase 1 because it was authored during the early
Shazam prototyping phase, but it actually exercises the Phase 6 Spotify
match path. Keep it here if you want to walk the repo numerically; it's
still self-contained.

Usage
-----
    python 01E_test_matching.py

It picks the first 10 audio files it finds under ``SORTED_ROOT``, reads
their ID3 tags, and tries to match each one against the Spotify Search API.
The script reports a pass/miss count at the end so you can decide whether
the Phase 6 engine will match at an acceptable rate on your library.

Dependencies
------------
- mutagen
- spotipy  (plus credentials — see .env.example)
=============================================================================
"""

from __future__ import annotations

import logging

import os
from pathlib import Path

from mutagen.easyid3 import EasyID3
from mutagen.flac import FLAC

import config

# Local helper that exposes a non-numeric-prefixed name we can import.
# spotify_auth.py wraps the OAuth dance so every phase-6 script shares
# one cache file.
from spotify_auth import get_spotify_client


def _read_tags(path: Path) -> dict:
    """Best-effort read of artist/title from a local file."""
    ext = path.suffix.lower()
    try:
        if ext == ".mp3":
            audio = EasyID3(path)
            return {
                "artist": (audio.get("artist") or [""])[0],
                "title": (audio.get("title") or [""])[0],
            }
        if ext == ".flac":
            audio = FLAC(path)
            return {
                "artist": (audio.get("artist") or [""])[0],
                "title": (audio.get("title") or [""])[0],
            }
    except Exception as exc:
        logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)
    return {"artist": "", "title": ""}


def _search_spotify(sp, title: str, artist: str) -> dict | None:
    """Run a Spotify Search query and return the top hit if any."""
    if not title:
        return None
    query = f"track:{title} artist:{artist}" if artist else f"track:{title}"
    try:
        result = sp.search(q=query, type="track", limit=1)
        items = result.get("tracks", {}).get("items", [])
        return items[0] if items else None
    except Exception:
        return None


def test_samples() -> None:
    print("--- Spotify match diagnostic (10-sample) ---")
    config.require_music_root()

    sp = get_spotify_client()

    # Collect the first 10 audio files under SORTED_ROOT.
    samples: list[Path] = []
    for root, dirs, files in os.walk(config.SORTED_ROOT):
        dirs[:] = [d for d in dirs if d not in config.SKIP_DIRNAMES]
        for file in files:
            p = Path(root) / file
            if p.suffix.lower() in {".mp3", ".flac"}:
                samples.append(p)
                if len(samples) >= 10:
                    break
        if len(samples) >= 10:
            break

    if not samples:
        print(f"No audio found under {config.SORTED_ROOT}.")
        return

    hits = 0
    for s in samples:
        meta = _read_tags(s)
        print(f"\nFile : {s.name}")
        print(f"Tags : {meta['artist']} - {meta['title']}")
        match = _search_spotify(sp, meta["title"], meta["artist"])
        if match:
            name = match["name"]
            artist = match["artists"][0]["name"]
            print(f"Spotify : [OK] {name} — {artist}")
            hits += 1
        else:
            print("Spotify : [MISS]")

    print(f"\n--- Result: {hits}/{len(samples)} matches ---")


if __name__ == "__main__":
    test_samples()
