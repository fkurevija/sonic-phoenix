"""
=============================================================================
Sonic Phoenix — Phase 5F: Nuclear scrub of non-music remnants
=============================================================================
Status : DESTRUCTIVE UTILITY — DELETES files outside ``SORTED_ROOT``.
         Read this header completely before running. The script never
         touches anything inside ``SORTED_ROOT`` or the safe-listed
         project directories, but EVERYTHING else under ``MUSIC_ROOT``
         is fair game.
Run if : Phase 1–4 have moved every track you care about into
         ``SORTED_ROOT``, and you want to delete the leftover scaffolding
         (cdrip nfos, m3u playlists, .db files, orphan jpegs, etc.).

What it deletes
---------------
- Files with a "garbage" extension:
  ``.db .ini .nfo .m3u .txt .html .pdf .log .sfv .md5 .cue .dat .bc!``
- Files whose lower-cased name appears in
  ``Thumbs.db / desktop.ini / albumartsmall.jpg / folder.jpg / albumart.pamp``
- Any image file (``.jpg .jpeg .png .bmp .gif``) — at this stage in the
  pipeline the Art Decorator (Phase 4E/4F) has already migrated everything
  worth keeping into ``SORTED_ROOT``, so anything left in the source tree
  is by definition surplus.
- Fragment files: ``.dat .piece_part .!ut``

What it does NOT delete
-----------------------
- Anything inside ``SORTED_ROOT``
- Anything inside any folder listed in ``SKIP_DIRNAMES`` (sonic-phoenix,
  .data, .venv, ffmpeg, Duplicates_Staging, etc.)
- Audio files (``.mp3 .flac .m4a .wav .ogg ...``) — if you still have
  loose audio outside ``SORTED_ROOT`` you should run Phase 5G/5H first.

After deleting files, it tries to ``rmdir`` each folder bottom-up.
Folders that still have unrecognised content are reported as
``[STUBBORN]`` so you can investigate manually.

THIS IS AN IRREVERSIBLE OPERATION. There is no dry-run flag. Move the
``MUSIC_ROOT`` somewhere safe (or run on a snapshot) if you are nervous.
=============================================================================
"""

from __future__ import annotations

import logging

import os
from pathlib import Path

import config
import pipeline_utils

GARBAGE_EXTS = {
    ".db", ".ini", ".nfo", ".m3u", ".txt", ".html", ".pdf",
    ".log", ".sfv", ".md5", ".cue", ".dat", ".bc!",
}
GARBAGE_NAMES = {
    "thumbs.db", "desktop.ini", "albumartsmall.jpg",
    "folder.jpg", "albumart.pamp",
}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".gif"}
FRAGMENT_EXTS = {".dat", ".piece_part", ".!ut"}


def nuclear_scrub() -> None:
    pipeline_utils.require_confirm("05F_final_scrub.py")
    print("--- Phase 5F: Nuclear scrub ---")
    config.require_music_root()

    sorted_root_str = str(config.SORTED_ROOT.resolve())
    stats = {"deleted_files": 0, "deleted_folders": 0}

    for root, dirs, files in os.walk(config.MUSIC_ROOT, topdown=False):
        current_dir = Path(root)
        # Never touch SORTED_ROOT subtree or any safe directory.
        if str(current_dir.resolve()).startswith(sorted_root_str):
            continue
        if any(part in config.SKIP_DIRNAMES for part in current_dir.parts):
            continue
        # Prune walk into safe dirs we never want to descend into anyway.
        dirs[:] = [d for d in dirs if d not in config.SKIP_DIRNAMES]

        for file in files:
            file_path = current_dir / file
            ext = file_path.suffix.lower()
            file_lower = file.lower()

            should_delete = (
                ext in GARBAGE_EXTS
                or file_lower in GARBAGE_NAMES
                or ext in IMAGE_EXTS
                or ext in FRAGMENT_EXTS
            )

            if should_delete:
                try:
                    file_path.unlink()
                    stats["deleted_files"] += 1
                except OSError as exc:
                    print(f"  [warn] {file}: {exc}")

        if current_dir == config.MUSIC_ROOT:
            continue

        try:
            remaining = os.listdir(root)
        except OSError:
            continue

        if not remaining:
            try:
                os.rmdir(root)
                stats["deleted_folders"] += 1
                print(f"[CLEAN] {current_dir.relative_to(config.MUSIC_ROOT)}")
            except OSError as exc:
                logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)
        else:
            try:
                rel = current_dir.relative_to(config.MUSIC_ROOT)
            except ValueError:
                rel = current_dir
            print(f"[STUBBORN] {rel} contains: {remaining[:5]}")

    print("\n--- Nuclear scrub complete ---")
    print(f"  files wiped    : {stats['deleted_files']}")
    print(f"  folders pruned : {stats['deleted_folders']}")


if __name__ == "__main__":
    nuclear_scrub()
