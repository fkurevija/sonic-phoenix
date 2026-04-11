"""
=============================================================================
Sonic Phoenix — Phase 3G: Single-folder consolidation diagnostic
=============================================================================
Status  : DEBUG TOOL — kept for developers who want to trace why a single
          artist folder is (or isn't) being picked up by the 3A consolidation
          pass.
Purpose : Show, for one file inside a target folder, exactly what the fast
          path in 03A would decide.

This is not part of the normal pipeline. It is a one-off debugging aid.

Usage
-----
    python 03G_diagnose_shankar.py "<SORTED_ROOT>/Hindi/Shankar-Ehsaan-Loy"

The positional argument is the artist folder to diagnose. The script reads
the ID3 tag of the first MP3 inside, runs it through the same cleaner 03A
uses, and prints the decision trace.
=============================================================================
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

from mutagen.easyid3 import EasyID3

import config


def clean_artist_name(name: str | None) -> str:
    if not name:
        return "Unknown"
    name = name.strip()
    separators = [r" & ", r", ", r" feat ", r" ft ", r" feat\. ", r" and ", r"; ", r" featuring "]
    pattern = "|".join(separators)
    primary = re.split(pattern, name, flags=re.IGNORECASE)[0].strip()
    primary = re.sub(r"[_.]+$", "", primary).strip()
    return primary.title()


def is_safe_consolidation(proposed: str, current: str) -> bool:
    if not proposed or not current:
        return False
    p = re.sub(r"\W+", "", proposed).lower()
    c = re.sub(r"\W+", "", current).lower()
    return p in c


def diagnose(folder: Path) -> None:
    config.require_music_root()

    if not folder.exists():
        print(f"[error] {folder} not found.")
        return

    mp3s = sorted(p for p in folder.iterdir() if p.suffix.lower() == ".mp3")
    if not mp3s:
        print(f"[info] no MP3 files in {folder}")
        return

    file_path = mp3s[0]
    try:
        audio = EasyID3(file_path)
        tag_artist = (audio.get("artist") or [None])[0]
    except Exception as exc:  # noqa: BLE001
        print(f"[error] could not read tags from {file_path.name}: {exc}")
        return

    proposed = clean_artist_name(tag_artist)

    print(f"--- {file_path.name} ---")
    print(f"  tag artist      : {tag_artist}")
    print(f"  proposed artist : {proposed!r}")
    print(f"  current folder  : {folder.name!r}")
    print(f"  fast-path match : {proposed == folder.name}")
    print(f"  safe to move?   : {is_safe_consolidation(proposed, folder.name)}")
    target = folder.parent / proposed
    print(f"  target dir      : {target}")
    print(f"  src == dst?     : {file_path == (target / file_path.name)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Diagnose a single artist folder")
    parser.add_argument(
        "folder",
        type=Path,
        help="Absolute path to the artist folder to diagnose",
    )
    args = parser.parse_args()
    diagnose(args.folder.resolve())


if __name__ == "__main__":
    main()
