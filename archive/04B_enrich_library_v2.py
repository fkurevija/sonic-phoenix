"""
=============================================================================
Sonic Phoenix — Phase 4B: Fuzzy-verified enrichment (HISTORICAL)
=============================================================================
Status : HISTORICAL — second enrichment iteration; superseded by 04I.
Run if : Reference for how the fuzzy-match verification pass works.

Improvements over 04A
---------------------
- Multiple search queries per track (full, cleaned artist, cleaned title)
- difflib fuzzy verification of iTunes and LrcLib responses (>0.6 ratio)
  before accepting a match, to avoid "close but wrong" matches
- Walks every language subfolder under SORTED_ROOT (language-agnostic)

This version still writes sidecar files (.jpg / .txt); it does NOT embed
the art or lyrics into ID3 tags. That happens in 04F and 04I.
=============================================================================
"""

from __future__ import annotations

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

PROGRESS_FILE = config.DATA_DIR / "enrichment_progress_v2.json"
ITUNES_URL = "https://itunes.apple.com/search"
LRCLIB_SEARCH_URL = "https://lrclib.net/api/search"

FUZZY_THRESHOLD = 0.6


def clean_artist(artist: str) -> str:
    """Return the primary performer by splitting on feature separators."""
    return re.split(r"[&,;]|feat\.|ft\.|vs\.", artist, flags=re.IGNORECASE)[0].strip()


def clean_title(title: str) -> str:
    """Strip bracketed annotations like ``[Remix]`` and ``(Radio Edit)``."""
    return re.sub(r"\[.*?\]|\(.*?\)", "", title).strip()


def fuzzy_ratio(s1: str, s2: str) -> float:
    return difflib.SequenceMatcher(None, s1.lower(), s2.lower()).ratio()


def get_tags(file_path: Path) -> tuple[str, str]:
    artist: str | None = None
    title: str | None = None
    try:
        if file_path.suffix.lower() == ".mp3":
            audio = EasyID3(file_path)
            artist = (audio.get("artist") or [None])[0]
            title = (audio.get("title") or [None])[0]
        elif file_path.suffix.lower() == ".flac":
            audio = FLAC(file_path)
            artist = (audio.get("artist") or [None])[0]
            title = (audio.get("title") or [None])[0]
    except Exception:  # noqa: BLE001
        pass
    if not artist:
        artist = file_path.parent.name
    if not title:
        title = file_path.stem
    return artist, title


def _search_queries(artist: str, title: str) -> list[str]:
    """Return fallback query strings in decreasing precision."""
    return [
        f"{artist} {title}",
        f"{clean_artist(artist)} {title}",
        f"{clean_artist(artist)} {clean_title(title)}",
    ]


def fetch_art(artist: str, title: str) -> str | None:
    """Return a 1000×1000 iTunes art URL after fuzzy verification."""
    for query in _search_queries(artist, title):
        try:
            params = urllib.parse.urlencode(
                {"term": query, "entity": "musicTrack", "limit": 5}
            )
            with urllib.request.urlopen(
                f"{ITUNES_URL}?{params}", timeout=config.NETWORK_TIMEOUT_SECONDS
            ) as resp:
                data = json.loads(resp.read().decode())
            for result in data.get("results", []):
                if (
                    fuzzy_ratio(artist, result.get("artistName", "")) > FUZZY_THRESHOLD
                    or fuzzy_ratio(title, result.get("trackName", "")) > FUZZY_THRESHOLD
                ):
                    art_url = result.get("artworkUrl100", "")
                    if art_url:
                        return art_url.replace("100x100", "1000x1000")
            time.sleep(0.5)
        except Exception:  # noqa: BLE001
            pass
    return None


def fetch_lyrics(artist: str, title: str) -> str | None:
    for query in _search_queries(artist, title):
        try:
            params = urllib.parse.urlencode({"q": query})
            req = urllib.request.Request(
                f"{LRCLIB_SEARCH_URL}?{params}",
                headers={"User-Agent": "sonic-phoenix/4B"},
            )
            with urllib.request.urlopen(req, timeout=config.NETWORK_TIMEOUT_SECONDS) as resp:
                results = json.loads(resp.read().decode())
            for res in results:
                if (
                    fuzzy_ratio(artist, res.get("artistName", "")) > FUZZY_THRESHOLD
                    or fuzzy_ratio(title, res.get("trackName", "")) > FUZZY_THRESHOLD
                ):
                    return res.get("plainLyrics") or res.get("syncedLyrics")
            time.sleep(0.5)
        except Exception:  # noqa: BLE001
            pass
    return None


def enrich_library_v2() -> None:
    print("--- Phase 4B: Fuzzy-verified enrichment ---")
    config.require_music_root()
    config.ensure_dirs()

    progress: dict = {}
    if PROGRESS_FILE.exists():
        try:
            with open(PROGRESS_FILE, "r", encoding="utf-8") as fh:
                progress = json.load(fh)
        except json.JSONDecodeError:
            progress = {}

    stats = {"art_success": 0, "lyrics_success": 0, "skipped": 0}

    files_to_process: list[Path] = []
    for root, dirs, files in os.walk(config.SORTED_ROOT):
        dirs[:] = [d for d in dirs if d not in config.SKIP_DIRNAMES]
        for f in files:
            p = Path(root) / f
            if p.suffix.lower() in {".mp3", ".flac"}:
                files_to_process.append(p)

    total = len(files_to_process)
    print(f"Found {total} tracks.\n")

    for idx, file_path in enumerate(files_to_process):
        art_path = file_path.with_suffix(".jpg")
        lyr_path = file_path.with_suffix(".txt")

        if art_path.exists() and lyr_path.exists():
            stats["skipped"] += 1
            continue

        artist, title = get_tags(file_path)
        print(f"[{idx}/{total}] {artist} - {title}")

        if not art_path.exists():
            art_url = fetch_art(artist, title)
            if art_url:
                try:
                    urllib.request.urlretrieve(art_url, art_path)
                    stats["art_success"] += 1
                    print("  [ART] ok")
                except Exception:  # noqa: BLE001
                    print("  [ART] save failed")

        if not lyr_path.exists():
            lyrics_text = fetch_lyrics(artist, title)
            if lyrics_text:
                try:
                    lyr_path.write_text(lyrics_text, encoding="utf-8")
                    stats["lyrics_success"] += 1
                    print("  [LYRICS] ok")
                except Exception:  # noqa: BLE001
                    print("  [LYRICS] write failed")

        if idx % 20 == 0:
            with open(PROGRESS_FILE, "w", encoding="utf-8") as fh:
                json.dump({"last_idx": idx, "stats": stats}, fh)

    print(f"\n--- Done ---")
    print(f"  art    : {stats['art_success']}")
    print(f"  lyrics : {stats['lyrics_success']}")
    print(f"  skipped: {stats['skipped']}")


if __name__ == "__main__":
    enrich_library_v2()
