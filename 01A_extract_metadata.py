"""
=============================================================================
Sonic Phoenix — Phase 1A: Initial metadata extraction (HISTORICAL)
=============================================================================
Status : HISTORICAL — kept for reference; superseded by 01D_shazam_all_files.py
Run if : You want to audit the state of the existing ID3 tags BEFORE running
         the Shazam pipeline. Useful as a sanity check or to see how much of
         your collection has junk metadata.

Background
----------
This was the original attempt at cataloguing the library using only existing
ID3 / FLAC / MP4 tags. It walks ``MUSIC_ROOT``, reads whatever metadata the
files already carry, and partitions the collection into two buckets:

    tagged_files   — both Artist AND Title are populated
    untagged_files — missing one or both core fields

The output is written to ``DATA_DIR / metadata_catalog.json``.

Why it was replaced
-------------------
Real-world collections routinely contain junk tags like ``Artist: 01`` or
``Title: SongsLover.pk`` that pass this script's "content-first" check but
are still garbage. Rather than write a brittle heuristic denoiser, we
decided to ignore local tags entirely and rebuild every tag from the
Shazam acoustic fingerprint. See ``decisions_and_issues.md`` → Phase 2
Update for the pivot.

You can still run this script to get a report on the state of your tags
before running Shazam. It is read-only — it does not modify any files.

Dependencies
------------
- mutagen
=============================================================================
"""

from __future__ import annotations

import json
import os
from pathlib import Path

# Mutagen gives us a uniform API across tag formats.
from mutagen.easyid3 import EasyID3
from mutagen.flac import FLAC
from mutagen.mp4 import MP4

import config


def get_metadata(filepath: Path) -> dict:
    """Return ``{artist, album, title, tracknumber}`` for a single audio file.

    Uses format-specific mutagen loaders so that MP3 (ID3), FLAC (Vorbis
    comments), and M4A/MP4 (iTunes atoms) all normalise to the same schema.
    Any read error returns an all-``None`` dict — we never raise from here
    because a single corrupt file should not abort the whole scan.
    """
    ext = filepath.suffix.lower()
    metadata: dict = {
        "artist": None,
        "album": None,
        "title": None,
        "tracknumber": None,
    }

    try:
        if ext == ".mp3":
            # EasyID3 gives us a friendly dict-like interface over ID3 frames.
            audio = EasyID3(filepath)
            metadata["artist"] = audio.get("artist", [None])[0]
            metadata["album"] = audio.get("album", [None])[0]
            metadata["title"] = audio.get("title", [None])[0]
            metadata["tracknumber"] = audio.get("tracknumber", [None])[0]

        elif ext == ".flac":
            audio = FLAC(filepath)
            metadata["artist"] = audio.get("artist", [None])[0]
            metadata["album"] = audio.get("album", [None])[0]
            metadata["title"] = audio.get("title", [None])[0]
            metadata["tracknumber"] = audio.get("tracknumber", [None])[0]

        elif ext in (".m4a", ".mp4", ".aac"):
            # M4A stores tags under four-byte iTunes atom keys; these three
            # are the canonical Artist / Album / Title atoms.
            audio = MP4(filepath)
            metadata["artist"] = (audio.tags.get("\xa9ART") or [None])[0]
            metadata["album"] = (audio.tags.get("\xa9alb") or [None])[0]
            metadata["title"] = (audio.tags.get("\xa9nam") or [None])[0]
            trkn = (audio.tags.get("trkn") or [(None, None)])[0]
            if trkn and trkn[0]:
                metadata["tracknumber"] = str(trkn[0])
    except Exception:
        # Corrupt file, missing tags, unreadable container — all benign.
        pass

    return metadata


def scan_metadata() -> None:
    """Walk ``MUSIC_ROOT`` and write a metadata catalog JSON."""
    print("--- Phase 1A: Metadata extraction ---")
    config.require_music_root()
    config.ensure_dirs()

    results: dict[str, list] = {"tagged_files": [], "untagged_files": []}
    scanned = 0

    for root, dirs, files in os.walk(config.MUSIC_ROOT):
        # Prune pipeline working directories so we don't re-process our own
        # state. Modifying ``dirs`` in place is the documented way to skip
        # subtrees with ``os.walk``.
        dirs[:] = [d for d in dirs if d not in config.SKIP_DIRNAMES]

        for file in files:
            path = Path(root) / file
            if path.suffix.lower() not in config.AUDIO_EXTENSIONS:
                continue

            scanned += 1
            meta = get_metadata(path)
            entry = {"path": str(path), "metadata": meta}

            # "Tagged" means we have at least the two fields the sorter needs
            # to build a <Artist>/<Title> path. Albums are nice to have but
            # not strictly required.
            if meta["artist"] and meta["title"]:
                results["tagged_files"].append(entry)
            else:
                results["untagged_files"].append(entry)

            if scanned % 100 == 0:
                print(f"  scanned {scanned} files...")

    print(f"\nScan complete: {scanned} files total")
    print(f"  tagged   : {len(results['tagged_files'])}")
    print(f"  untagged : {len(results['untagged_files'])}")

    with open(config.METADATA_CATALOG, "w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=4)
    print(f"\nCatalog written → {config.METADATA_CATALOG}")


if __name__ == "__main__":
    scan_metadata()
