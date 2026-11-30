"""
=============================================================================
Sonic Phoenix — Phase 4F: Deep art sync (orphan recovery + HD fetch)
=============================================================================
Status : HISTORICAL — second-generation art tool. Superseded by 04I,
         but the orphan-art recovery pass here is unique and worth
         keeping as a reference.
Run if : You suspect the original (pre-sort) library still has hand-
         picked album art lying around in folders the 04E pass did not
         match. This script does a more aggressive
         "Artist/Album lower-cased name match" lookup.

What it does
------------
1. **Index Sorted/.** Builds a dictionary keyed by ``"<artist>/<album>"``
   (lower-cased) → absolute path of every ``Lang/Artist/Album`` folder
   it finds under ``SORTED_ROOT``.
2. **Orphan recovery.** Walks the rest of ``MUSIC_ROOT`` (skipping safe
   directories) looking for image files inside folders whose two-part
   tail (``parent/folder``) matches an entry in the index. Matches are
   copied across.
3. **HD cover fetch.** For every ``Lang/Artist/Album`` folder that does
   not yet have a ``cover.jpg`` / ``folder.jpg`` / ``albumart.jpg``,
   queries iTunes for the artist+album and downloads the result.
4. **Cleanup.** Prunes empty folders under ``MUSIC_ROOT``.

Note: this script reads/writes the filesystem only — no Shazam state
files needed.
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

import config

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tif", ".tiff"}
GOOD_COVER_NAMES = {"cover.jpg", "folder.jpg", "albumart.jpg"}


def fetch_itunes_art(artist: str, album: str) -> str | None:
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
            return data["results"][0]["artworkUrl100"].replace(
                "100x100bb", "600x600bb"
            )
    except Exception:  # noqa: BLE001
        pass
    return None


def cleanup_dirs(root_path: Path) -> None:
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


def deep_art_sync() -> None:
    print("--- Phase 4F: Deep art sync ---")
    config.require_music_root()

    if not config.SORTED_ROOT.exists():
        print(f"[error] {config.SORTED_ROOT} does not exist.")
        return

    stats = {"local_migrated": 0, "fetched": 0}

    # ---- 1. Index every Lang/Artist/Album folder under SORTED_ROOT ----
    print("[1/3] Indexing sorted library...")
    sorted_map: dict[str, Path] = {}
    for root, _dirs, _files in os.walk(config.SORTED_ROOT):
        path = Path(root)
        try:
            rel = path.relative_to(config.SORTED_ROOT).parts
        except ValueError:
            continue
        if len(rel) >= 3:
            # rel = (Lang, Artist, Album, ...) — use Artist/Album as key.
            key = f"{rel[1].lower()}/{rel[2].lower()}"
            sorted_map[key] = path

    # ---- 2. Walk MUSIC_ROOT looking for orphaned art ----
    print("[2/3] Migrating orphaned art...")
    for root, dirs, files in os.walk(config.MUSIC_ROOT):
        current_dir = Path(root)
        # Prune walk inside safe dirs.
        dirs[:] = [d for d in dirs if d not in config.SKIP_DIRNAMES]
        if any(part in config.SKIP_DIRNAMES for part in current_dir.parts):
            continue

        images = [f for f in files if Path(f).suffix.lower() in IMAGE_EXTS]
        if not images:
            continue

        try:
            parts = current_dir.relative_to(config.MUSIC_ROOT).parts
        except ValueError:
            continue
        if len(parts) < 2:
            continue

        key = f"{parts[-2].lower()}/{parts[-1].lower()}"
        target = sorted_map.get(key)
        if not target:
            continue

        for img in images:
            src = current_dir / img
            dst = target / img
            if not dst.exists():
                try:
                    shutil.copy2(src, dst)
                    stats["local_migrated"] += 1
                    print(f"[SYNC] {img} -> {target.name}")
                except OSError as exc:
                    logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)

    # ---- 3. iTunes HD fetch for albums missing a canonical cover ----
    print("[3/3] Fetching missing HD covers...")
    for root, _dirs, files in os.walk(config.SORTED_ROOT):
        path = Path(root)
        try:
            parts = path.relative_to(config.SORTED_ROOT).parts
        except ValueError:
            continue
        if len(parts) != 3:
            continue
        _lang, artist, album = parts
        if artist.lower() == "unknown" or album.lower() == "unknown album":
            continue

        if any(f.lower() in GOOD_COVER_NAMES for f in files):
            continue

        print(f"[SEARCH] {artist} - {album}")
        art_url = fetch_itunes_art(artist, album)
        if art_url:
            try:
                urllib.request.urlretrieve(art_url, path / "cover.jpg")
                stats["fetched"] += 1
                print(f"[HD] {album}")
            except OSError as exc:
                logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)

    print("\n[CLEANUP] Pruning empty folders...")
    cleanup_dirs(config.MUSIC_ROOT)

    print("\n--- Deep art sync complete ---")
    print(f"  orphan art recovered : {stats['local_migrated']}")
    print(f"  HD covers fetched    : {stats['fetched']}")


if __name__ == "__main__":
    deep_art_sync()
