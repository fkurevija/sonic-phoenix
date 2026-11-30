"""
=============================================================================
Sonic Phoenix — Phase 4E: Local art migration + iTunes cover fetch
=============================================================================
Status : HISTORICAL — first-pass art decorator. Superseded by 04F (deep
         art sync) and 04I (canonical polish + enrich). Keep for the
         "scan original parents for collector art" pattern, which 04F
         and 04I do not replicate.

What it does
------------
Two passes:

1. **Local migration.** For every hash in the SHA-256 catalog, walks the
   *original* parent directory of the source file and copies any image
   sidecars (jpg/png/bmp/gif/tif) into the new sorted destination so
   that hand-curated cover art the user already had on disk is not
   lost during reorganisation.
2. **iTunes fetch.** For identified tracks whose destination folder
   still has no art after the local pass, queries the iTunes Search
   API for ``<artist> <album>`` and saves the result to ``cover.jpg``.
   The 100×100 thumbnail URL is rewritten to 600×600 before download.

Then prunes empty folders under ``MUSIC_ROOT`` (skipping the safe-list).

Inputs
------
- ``HASH_CATALOG``     — SHA-256 catalog from 02A
- ``SHAZAM_HASH_RESULTS`` — Shazam results from 01C/01D

Outputs
-------
- ``cover.jpg`` files placed inside the appropriate album folder
- empty source folders removed (after their tracks have been moved)
=============================================================================
"""

from __future__ import annotations

import logging

import json
import os
import shutil
import urllib.parse
import urllib.request
from pathlib import Path

from langdetect import DetectorFactory, detect

import config

# Deterministic langdetect output across runs.
DetectorFactory.seed = 0

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tif", ".tiff"}

LANG_MAP = {
    "hi": "Hindi", "pa": "Punjabi", "en": "English", "te": "Telugu",
    "ta": "Tamil", "es": "Spanish", "fr": "French", "de": "German",
    "it": "Italian", "nl": "Dutch", "pt": "Portuguese", "ru": "Russian",
    "ja": "Japanese", "ko": "Korean", "id": "Indonesian", "tr": "Turkish",
    "ar": "Arabic",
}


def detect_lang(text: str) -> str:
    try:
        code = detect(text)
        return LANG_MAP.get(code, code.upper())
    except Exception:  # noqa: BLE001
        return "Unknown"


def sanitize_name(name: str | None, max_length: int = 100) -> str:
    if not name:
        return "Unknown"
    for char in '<>:"/\\|?*':
        name = name.replace(char, "_")
    return name.strip()[:max_length].strip().rstrip(".")


def fetch_itunes_art(artist: str, album: str) -> str | None:
    """Return a 600×600 iTunes cover URL, or ``None``."""
    try:
        query = f"{artist} {album}"
        url = (
            "https://itunes.apple.com/search?"
            f"term={urllib.parse.quote(query)}&entity=album&limit=1"
        )
        with urllib.request.urlopen(
            url, timeout=config.NETWORK_TIMEOUT_SECONDS
        ) as response:
            data = json.loads(response.read().decode())
        if data.get("resultCount", 0) > 0:
            art_url = data["results"][0]["artworkUrl100"]
            return art_url.replace("100x100bb", "600x600bb")
    except Exception:  # noqa: BLE001
        pass
    return None


def cleanup_dirs(root_path: Path) -> None:
    """Recursively delete empty folders under ``root_path`` (skipping safe dirs)."""
    skip = config.SKIP_DIRNAMES
    for root, _dirs, _files in os.walk(root_path, topdown=False):
        current_dir = Path(root)
        if any(part in skip for part in current_dir.parts):
            continue
        if current_dir == root_path:
            continue
        try:
            if not os.listdir(root):
                os.rmdir(root)
                print(f"[CLEANUP] {root}")
        except OSError as exc:
            logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)


def migrate_and_fetch() -> None:
    print("--- Phase 4E: Art decorator ---")
    config.require_music_root()

    if not config.HASH_CATALOG.exists() or not config.SHAZAM_HASH_RESULTS.exists():
        print("[error] required state files missing (run 02A and 01C/01D first).")
        return

    catalog = json.loads(config.HASH_CATALOG.read_text(encoding="utf-8"))
    shazam_results = json.loads(
        config.SHAZAM_HASH_RESULTS.read_text(encoding="utf-8")
    )

    hashes = catalog.get("hashes", {})
    stats = {"local_moved": 0, "fetched": 0}
    processed_folders: set[Path] = set()

    print("\n[Step 1/2] Migrating local art...")
    for h, paths in hashes.items():
        if not paths:
            continue

        result = shazam_results.get(h, {})
        is_id = result.get("success", False)

        # ---- Compute the destination folder for this hash ----
        if is_id:
            artist = sanitize_name(result.get("artist", "Unknown"), 40)
            title = sanitize_name(result.get("title", ""), 60)
            album = sanitize_name(result.get("album", "Unknown Album"), 40)
            lang = detect_lang(f"{artist} {title}")
            dest_dir = config.SORTED_ROOT / lang / artist / album
        else:
            primary_path = Path(paths[0])
            lang = detect_lang(primary_path.stem)
            try:
                rel_path = primary_path.relative_to(config.MUSIC_ROOT)
                dest_dir = config.UNIDENTIFIED_DIR / lang / rel_path.parent
            except ValueError:
                dest_dir = config.UNIDENTIFIED_DIR / lang

        if not dest_dir.exists():
            continue

        # ---- Pass 1: harvest images from the original parent folder ----
        old_parent = Path(paths[0]).parent
        if old_parent.exists() and old_parent not in processed_folders:
            for item in old_parent.iterdir():
                if item.suffix.lower() in IMAGE_EXTS:
                    target_art = dest_dir / item.name
                    if not target_art.exists():
                        try:
                            shutil.copy2(item, target_art)
                            stats["local_moved"] += 1
                            print(f"[LOCAL] {item.name} -> {dest_dir.name}")
                        except OSError as exc:
                            logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)
            processed_folders.add(old_parent)

        # ---- Pass 2: iTunes fetch for identified albums missing art ----
        if is_id and not any(
            f.suffix.lower() in IMAGE_EXTS for f in dest_dir.iterdir()
        ):
            artist_raw = result.get("artist")
            album_raw = result.get("album")
            if artist_raw and album_raw and dest_dir not in processed_folders:
                print(f"[SEARCH] {artist_raw} - {album_raw}")
                art_url = fetch_itunes_art(artist_raw, album_raw)
                if art_url:
                    try:
                        urllib.request.urlretrieve(art_url, dest_dir / "cover.jpg")
                        stats["fetched"] += 1
                        print(f"[FETCH] {dest_dir.name}")
                    except OSError as exc:
                        logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)
                processed_folders.add(dest_dir)

    print("\n[Step 2/2] Pruning empty folders...")
    cleanup_dirs(config.MUSIC_ROOT)

    print("\n--- Art mission complete ---")
    print(f"  local images migrated : {stats['local_moved']}")
    print(f"  internet covers fetched: {stats['fetched']}")


if __name__ == "__main__":
    migrate_and_fetch()
