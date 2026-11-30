"""
=============================================================================
Sonic Phoenix — Phase 3F: Folder flattener + optional language merge
=============================================================================
Status  : UTILITY — run at the end of Phase 3 to collapse "Unknown Album"
          wrappers and optionally merge several ISO language codes into a
          single folder.
Purpose : Two jobs, both safe:

  1. **Flatten "Unknown Album" wrappers.** Move every track out of any
     folder named ``Unknown Album`` into its parent artist folder, then
     delete the now-empty wrapper. This gives you
     ``Artist/Track.mp3`` instead of ``Artist/Unknown Album/Track.mp3``
     for tracks we couldn't pin to a real album.
  2. **Merge language buckets (optional).** If you pass ``--merge``, the
     script also collapses every immediate language subfolder whose name
     appears in a merge group into a single canonical folder. The
     original project used this to fold ``hi``, ``pa``, ``ur``, ``te``,
     ``ta`` et al into a single ``Hindi`` bucket because the user listens
     to all of them in one playlist.

Merge groups
------------
Merge groups are specified in ``config/language_hints/merge_groups.json``
as ``{"<Canonical>": ["<alias1>", "<alias2>", …]}``. Example::

    {
      "Hindi":  ["hi", "pa", "ur", "punjabi", "urdu"],
      "Tamil":  ["ta", "te", "kn", "ml"]
    }

Case-insensitive matching. Folders not listed in any group are left alone,
so unrelated languages (``Japanese``, ``Portuguese`` …) are never touched.

Read if you want to flatten; add ``--merge`` only if you explicitly want
the language-merge behaviour too.
=============================================================================
"""

from __future__ import annotations

import logging

import argparse
import json
import os
import shutil
from pathlib import Path

import config

MERGE_GROUPS_FILE = (
    config._REPO_DIR / "config" / "language_hints" / "merge_groups.json"
)


def _load_merge_groups() -> dict[str, set[str]]:
    if not MERGE_GROUPS_FILE.exists():
        return {}
    try:
        raw = json.loads(MERGE_GROUPS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return {k: {str(v).lower() for v in vs} for k, vs in raw.items() if vs}


def _canonical_lang(lang_name: str, groups: dict[str, set[str]]) -> str:
    """Map a folder name to its canonical language bucket."""
    lower = lang_name.lower()
    for canonical, aliases in groups.items():
        if lower == canonical.lower() or lower in aliases:
            return canonical
    return lang_name


def simplify_library(merge: bool) -> None:
    print("--- Phase 3F: Flatten & (optionally) merge ---")
    config.require_music_root()

    if not config.SORTED_ROOT.exists():
        print(f"[error] {config.SORTED_ROOT} does not exist.")
        return

    groups = _load_merge_groups() if merge else {}
    if merge and not groups:
        print(
            f"[warn] --merge requested but {MERGE_GROUPS_FILE} is empty/missing."
        )

    stats = {"consolidated": 0, "flattened": 0, "pruned": 0}

    for lang_dir in list(config.SORTED_ROOT.iterdir()):
        if not lang_dir.is_dir() or lang_dir.name in config.SKIP_DIRNAMES:
            continue
        if lang_dir.name == "Unidentified":
            continue

        target_lang = _canonical_lang(lang_dir.name, groups) if merge else lang_dir.name
        target_lang_dir = config.SORTED_ROOT / target_lang
        target_lang_dir.mkdir(exist_ok=True)

        if target_lang != lang_dir.name:
            print(f"[MERGE] {lang_dir.name} → {target_lang}")

        for artist_dir in list(lang_dir.iterdir()):
            if not artist_dir.is_dir():
                continue

            target_artist_dir = target_lang_dir / artist_dir.name
            target_artist_dir.mkdir(exist_ok=True)

            # Walk the artist's immediate children (album folders).
            for album_dir in list(artist_dir.iterdir()):
                if not album_dir.is_dir():
                    # Loose files at the artist root already — leave them.
                    continue

                is_unknown = album_dir.name.lower() in {"unknown album", "unknown"}

                for file in list(album_dir.iterdir()):
                    if not file.is_file():
                        continue

                    if is_unknown:
                        dest = target_artist_dir / file.name
                        stats["flattened"] += 1
                    else:
                        album_target = target_artist_dir / album_dir.name
                        album_target.mkdir(exist_ok=True)
                        dest = album_target / file.name

                    if dest.exists() and dest != file:
                        dest = dest.with_stem(f"{dest.stem}_dup")

                    try:
                        shutil.move(str(file), str(dest))
                        stats["consolidated"] += 1
                    except Exception as exc:  # noqa: BLE001
                        print(f"  [err] {file.name}: {exc}")

    # Prune empty folders under SORTED_ROOT.
    for root, _dirs, _files in os.walk(config.SORTED_ROOT, topdown=False):
        if Path(root) == config.SORTED_ROOT:
            continue
        try:
            if not os.listdir(root):
                os.rmdir(root)
                stats["pruned"] += 1
        except OSError as exc:
            logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)

    print("\n--- Done ---")
    print(f"  tracks moved    : {stats['consolidated']}")
    print(f"  albums flattened: {stats['flattened']}")
    print(f"  folders pruned  : {stats['pruned']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Sonic Phoenix — 3F flattener")
    parser.add_argument(
        "--merge",
        action="store_true",
        help="Also merge language folders per config/language_hints/merge_groups.json",
    )
    args = parser.parse_args()
    simplify_library(merge=args.merge)


if __name__ == "__main__":
    main()
