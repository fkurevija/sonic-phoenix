"""
=============================================================================
Sonic Phoenix — Phase 4A: Initial enrichment prototype (HISTORICAL)
=============================================================================
Status : HISTORICAL — first conceptual enrichment script; superseded by
         04I_polish_and_enrich_v6.py, which handles rate limiting,
         denoising, and ID3 writeback.
Run if : You want the minimum viable reference for how the iTunes + LrcLib
         fetches work. 04I is the script you actually want to run.

What it does
------------
1. Walks every audio file under ``SORTED_ROOT``.
2. Reads artist/title from tags (falling back to the ``<Artist>/<Title>``
   path convention if tags are missing).
3. For each file that does NOT already have a ``.jpg`` cover sidecar or
   ``.txt`` lyric sidecar:
     - Fetches 1000×1000 album art from iTunes Search.
     - Fetches lyrics from LrcLib.
4. Persists progress to ``DATA_DIR / enrichment_progress.json`` so reruns
   are cheap.

This script writes sidecar files next to each audio file. It never embeds
the art or lyrics into the audio tags themselves — that is the job of
04F (art sync) and 04I (polish).

Dependencies
------------
- mutagen
=============================================================================
"""

from __future__ import annotations

import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path

from mutagen.easyid3 import EasyID3
from mutagen.flac import FLAC

import config

PROGRESS_FILE = config.DATA_DIR / "enrichment_progress.json"
ITUNES_URL = "https://itunes.apple.com/search"
LRCLIB_URL = "https://lrclib.net/api/get"


def get_tags(file_path: Path) -> tuple[str, str]:
    """Read ``(artist, title)`` from tags, falling back to the folder path."""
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

    # Strip common filename clutter like "(Remix)" and " - Title".
    title = title.split(" (")[0].split(" - ")[-1].strip()
    return artist, title


def fetch_art(artist: str, title: str) -> str | None:
    """Return a 1000×1000 iTunes art URL, or ``None``."""
    try:
        params = urllib.parse.urlencode(
            {"term": f"{artist} {title}", "entity": "musicTrack", "limit": 1}
        )
        with urllib.request.urlopen(
            f"{ITUNES_URL}?{params}", timeout=config.NETWORK_TIMEOUT_SECONDS
        ) as resp:
            data = json.loads(resp.read().decode())
        if data.get("resultCount", 0) > 0:
            art_url = data["results"][0].get("artworkUrl100", "")
            if art_url:
                # iTunes serves 100x100 by default; swap the size suffix.
                return art_url.replace("100x100", "1000x1000")
    except Exception:  # noqa: BLE001
        pass
    return None


def fetch_lyrics(artist: str, title: str) -> str | None:
    """Return plain or synced lyrics from LrcLib, or ``None``."""
    try:
        params = urllib.parse.urlencode({"artist_name": artist, "track_name": title})
        with urllib.request.urlopen(
            f"{LRCLIB_URL}?{params}", timeout=config.NETWORK_TIMEOUT_SECONDS
        ) as resp:
            data = json.loads(resp.read().decode())
        return data.get("plainLyrics") or data.get("syncedLyrics")
    except Exception:  # noqa: BLE001
        return None


def enrich_library() -> None:
    print("--- Phase 4A: Basic enrichment ---")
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
    print(f"Found {total} tracks. Starting enrichment...\n")

    for idx, file_path in enumerate(files_to_process):
        file_id = str(file_path.relative_to(config.SORTED_ROOT))
        state = progress.get(file_id, {"art": False, "lyrics": False})

        art_path = file_path.with_suffix(".jpg")
        lyr_path = file_path.with_suffix(".txt")
        if art_path.exists():
            state["art"] = True
        if lyr_path.exists():
            state["lyrics"] = True

        if state["art"] and state["lyrics"]:
            stats["skipped"] += 1
            continue

        artist, title = get_tags(file_path)
        print(f"[{idx}/{total}] {artist} - {title}")

        if not state["art"]:
            art_url = fetch_art(artist, title)
            if art_url:
                try:
                    urllib.request.urlretrieve(art_url, art_path)
                    state["art"] = True
                    stats["art_success"] += 1
                    print("  [ART] ok")
                except Exception:  # noqa: BLE001
                    print("  [ART] save failed")

        if not state["lyrics"]:
            lyrics_text = fetch_lyrics(artist, title)
            if lyrics_text:
                try:
                    lyr_path.write_text(lyrics_text, encoding="utf-8")
                    state["lyrics"] = True
                    stats["lyrics_success"] += 1
                    print("  [LYRICS] ok")
                except Exception:  # noqa: BLE001
                    print("  [LYRICS] save failed")

        progress[file_id] = state
        if idx % 10 == 0:
            with open(PROGRESS_FILE, "w", encoding="utf-8") as fh:
                json.dump(progress, fh, indent=4)

        time.sleep(0.3)  # gentle self-throttle

    with open(PROGRESS_FILE, "w", encoding="utf-8") as fh:
        json.dump(progress, fh, indent=4)

    print(f"\n--- Done ---")
    print(f"  art fetched    : {stats['art_success']}")
    print(f"  lyrics fetched : {stats['lyrics_success']}")
    print(f"  already clean  : {stats['skipped']}")


if __name__ == "__main__":
    enrich_library()
