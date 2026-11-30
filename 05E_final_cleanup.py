"""
=============================================================================
Sonic Phoenix — Phase 5E: Empty-folder vacuum + census
=============================================================================
Status : UTILITY — first-pass janitorial sweep over ``SORTED_ROOT``.
Run if : Your sort is done and you want a quick "did everything land?"
         report plus a clean filesystem.

What it does
------------
1. Counts every audio file under ``SORTED_ROOT`` recursively.
2. Walks the tree bottom-up; any folder that is empty OR contains only
   "junk" files (Thumbs.db, desktop.ini, cover.jpg, folder.jpg) is
   removed via ``shutil.rmtree`` so the only thing left in the tree is
   real music + its enrichment sidecars.
3. Prints the final track count.

The script never touches files at the top two levels of ``SORTED_ROOT``
(the root itself and the per-language directories), so a misbehaving
heuristic cannot accidentally collapse a whole language bucket.
=============================================================================
"""

from __future__ import annotations

import logging

import os
import shutil
from pathlib import Path

import config

JUNK_FILES = {"cover.jpg", "folder.jpg", "thumbs.db", "desktop.ini"}


def cleanup() -> None:
    print("--- Phase 5E: Final cleanup + census ---")
    config.require_music_root()

    if not config.SORTED_ROOT.exists():
        print(f"[error] {config.SORTED_ROOT} does not exist.")
        return

    track_count = 0
    folders_removed = 0

    # 1. Census
    for _root, _dirs, files in os.walk(config.SORTED_ROOT):
        for f in files:
            if Path(f).suffix.lower() in config.AUDIO_EXTENSIONS:
                track_count += 1

    # 2. Bottom-up empty / junk-only folder pruning
    for root, _dirs, _files in os.walk(config.SORTED_ROOT, topdown=False):
        current_path = Path(root)
        # Never touch the root or top-level language folders.
        if current_path == config.SORTED_ROOT:
            continue
        if current_path.parent == config.SORTED_ROOT:
            continue

        try:
            remaining = [f.lower() for f in os.listdir(root)]
        except OSError:
            continue

        if not remaining or all(f in JUNK_FILES for f in remaining):
            try:
                shutil.rmtree(root)
                folders_removed += 1
            except OSError as exc:
                logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)

    print(f"\nTotal tracks: {track_count}")
    print(f"Folders pruned: {folders_removed}")


if __name__ == "__main__":
    cleanup()
