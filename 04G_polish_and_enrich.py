"""
=============================================================================
Sonic Phoenix — Phase 4G: Polish + enrich (v3, HISTORICAL)
=============================================================================
Status : HISTORICAL — third-iteration master polisher. Superseded by 04I,
         which adds country-rotated iTunes lookups, retries, ID3 art
         embedding, and concurrency. Keep 04G for the denoise regex and
         the file-rename logic.

Pipeline per track
------------------
1. Read tags (or parse the filename) and run them through ``denoise()``,
   which strips junk like ``www.example.pk``, ``[320kbps]``, "official
   video" tags, and leading track numbers.
2. Query the iTunes Search API with three fallback queries
   (``artist+title``, ``title``, ``first-artist+title``) and
   fuzzy-verify the result with difflib.
3. If a confident match is found:
     a. Rewrite the file's ID3/Vorbis tags to the canonical metadata.
     b. Rename the file to the official title (with collision-avoidance
        ``(1)``, ``(2)`` suffixes).
     c. Download a 1000×1000 sidecar ``.jpg``.
     d. Fetch lyrics from LrcLib (also fuzzy-verified) into a sidecar
        ``.txt``.
4. Sleep 0.4 s between tracks to be polite to the free APIs.

This version walks every language folder under ``SORTED_ROOT`` (the
original was hardcoded to English/Hindi).
=============================================================================
"""

from __future__ import annotations

import logging

import difflib
import json
import os
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

from mutagen.easyid3 import EasyID3
from mutagen.flac import FLAC

import config

PROGRESS_FILE = config.DATA_DIR / "enrichment_progress_v3.json"
ITUNES_URL = "https://itunes.apple.com/search"
LRCLIB_SEARCH_URL = "https://lrclib.net/api/search"

# Patterns we want to scrub out of artist/title strings before querying
# the iTunes API. These are common junk fragments found in tag fields.
JUNK_PATTERNS = [
    r"www\..*?\.(pk|in|com|cc|net|org)",
    r"songslover", r"pagalworld", r"djmaza", r"mp3mad", r"hungamatime",
    r"\[.*?\]", r"\(.*?\)",
    r"128kbps", r"320kbps", r"vbr", r"hq",
    r"official video", r"full song", r"remix by.*",
]


def denoise(text: str | None) -> str:
    """Strip leading track numbers and known junk patterns."""
    if not text:
        return ""
    clean = re.sub(r"^(\d+[-.])+\s*", "", text)
    for pattern in JUNK_PATTERNS:
        clean = re.sub(pattern, "", clean, flags=re.IGNORECASE)
    return clean.strip()


def get_fuzzy_ratio(s1: str, s2: str) -> float:
    return difflib.SequenceMatcher(None, s1.lower(), s2.lower()).ratio()


def get_tags_v4(file_path: Path) -> tuple[str, str]:
    """Return ``(artist, title)`` after denoising. Falls back to filename."""
    artist: str | None = None
    title: str | None = None
    try:
        if file_path.suffix.lower() == ".mp3":
            audio = EasyID3(file_path)
            artist = (audio.get("artist") or [None])[0]
            title = (audio.get("title") or [None])[0]
    except Exception:  # noqa: BLE001
        pass

    if not artist or artist.lower() in ("unknown", "various artists", "va"):
        filename = file_path.stem
        if " - " in filename:
            parts = filename.split(" - ")
            artist = parts[0]
            title = " ".join(parts[1:])
        else:
            artist = file_path.parent.name
            title = filename

    return denoise(artist), denoise(title)


def fetch_official_metadata(artist: str, title: str) -> dict | None:
    """Fuzzy-verified iTunes lookup with three fallback queries."""
    search_queries = [
        f"{artist} {title}",
        title,
        f"{artist.split(',')[0]} {title}",
    ]
    for query in search_queries:
        try:
            params = urllib.parse.urlencode(
                {"term": query, "entity": "musicTrack", "limit": 5}
            )
            with urllib.request.urlopen(
                f"{ITUNES_URL}?{params}", timeout=config.NETWORK_TIMEOUT_SECONDS
            ) as response:
                data = json.loads(response.read().decode())
            for result in data.get("results", []):
                if get_fuzzy_ratio(title, result.get("trackName", "")) > 0.7:
                    art_url = result.get("artworkUrl100", "").replace(
                        "100x100", "1000x1000"
                    )
                    return {
                        "artist": result.get("artistName", ""),
                        "title": result.get("trackName", ""),
                        "album": result.get("collectionName", ""),
                        "art_url": art_url,
                    }
            time.sleep(0.3)
        except Exception:  # noqa: BLE001
            pass
    return None


def update_tags(file_path: Path, meta: dict) -> bool:
    try:
        if file_path.suffix.lower() == ".mp3":
            audio = EasyID3(file_path)
        elif file_path.suffix.lower() == ".flac":
            audio = FLAC(file_path)
        else:
            return False
        audio["artist"] = meta["artist"]
        audio["title"] = meta["title"]
        audio["album"] = meta["album"]
        audio.save()
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"  [TAG ERROR] {exc}")
        return False


def rename_file(file_path: Path, official_title: str) -> Path:
    """Rename to ``<official title>.<ext>`` with collision suffixes."""
    try:
        clean_title = "".join(
            c for c in official_title if c.isalnum() or c in (" ", "-", "_")
        ).strip()
        if not clean_title:
            return file_path

        new_path = file_path.parent / f"{clean_title}{file_path.suffix}"
        if file_path == new_path:
            return file_path

        counter = 1
        while new_path.exists():
            new_path = file_path.parent / f"{clean_title} ({counter}){file_path.suffix}"
            counter += 1

        os.rename(file_path, new_path)
        return new_path
    except OSError:
        return file_path


def fetch_lyrics_v3(artist: str, title: str) -> str | None:
    try:
        params = urllib.parse.urlencode({"q": f"{artist} {title}"})
        req = urllib.request.Request(
            f"{LRCLIB_SEARCH_URL}?{params}",
            headers={"User-Agent": "sonic-phoenix/4G"},
        )
        with urllib.request.urlopen(
            req, timeout=config.NETWORK_TIMEOUT_SECONDS
        ) as response:
            results = json.loads(response.read().decode())
        for res in results:
            if get_fuzzy_ratio(title, res.get("trackName", "")) > 0.7:
                return res.get("plainLyrics") or res.get("syncedLyrics")
    except Exception:  # noqa: BLE001
        pass
    return None


def polish_and_enrich() -> None:
    print("--- Phase 4G: Polish + enrich ---")
    config.require_music_root()
    config.ensure_dirs()

    progress: dict = {}
    if PROGRESS_FILE.exists():
        try:
            progress = json.loads(PROGRESS_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            progress = {}

    stats = {"denoised": 0, "art": 0, "lyrics": 0, "renamed": 0}

    files_to_process: list[Path] = []
    for root, dirs, files in os.walk(config.SORTED_ROOT):
        dirs[:] = [d for d in dirs if d not in config.SKIP_DIRNAMES]
        for f in files:
            if f.lower().endswith((".mp3", ".flac")):
                files_to_process.append(Path(root) / f)

    total = len(files_to_process)
    print(f"Total tracks to polish: {total}\n")

    for idx, file_path in enumerate(files_to_process):
        orig_artist, orig_title = get_tags_v4(file_path)
        print(f"[{idx}/{total}] {orig_artist} - {orig_title}")

        meta = fetch_official_metadata(orig_artist, orig_title)
        current_file = file_path

        if meta:
            if update_tags(current_file, meta):
                print(f"  [METADATA] {meta['title']}")
                stats["denoised"] += 1

            new_file = rename_file(current_file, meta["title"])
            if new_file != current_file:
                print(f"  [RENAME] {current_file.name} -> {new_file.name}")
                current_file = new_file
                stats["renamed"] += 1

            art_path = current_file.with_suffix(".jpg")
            if not art_path.exists() and meta.get("art_url"):
                try:
                    urllib.request.urlretrieve(meta["art_url"], art_path)
                    stats["art"] += 1
                    print("  [ART] ok")
                except OSError as exc:
                    logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)

            lyr_path = current_file.with_suffix(".txt")
            if not lyr_path.exists():
                lyrics = fetch_lyrics_v3(meta["artist"], meta["title"])
                if lyrics:
                    try:
                        lyr_path.write_text(lyrics, encoding="utf-8")
                        stats["lyrics"] += 1
                        print("  [LYRICS] ok")
                    except OSError as exc:
                        logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)

        time.sleep(0.4)

        if idx % 50 == 0:
            try:
                PROGRESS_FILE.write_text(
                    json.dumps({"last_idx": idx, "stats": stats}),
                    encoding="utf-8",
                )
            except OSError as exc:
                logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)

    print("\n--- Polishing complete ---")
    print(f"  metadata synced : {stats['denoised']}")
    print(f"  files renamed   : {stats['renamed']}")
    print(f"  art fetched     : {stats['art']}")
    print(f"  lyrics fetched  : {stats['lyrics']}")


if __name__ == "__main__":
    polish_and_enrich()
