"""
=============================================================================
Sonic Phoenix — Common Sense Sort (UTILITY)
=============================================================================
Status : UTILITY — non-destructive sibling of ``absolute_zero_sort.py``.
         Classifies artist folders sitting in ``Audit_Needed`` using the
         same language hint files, moves their audio into the matched
         language bucket, then prunes empty folders but LEAVES the
         Unidentified tree intact so the user can review whatever is
         still unclassified.
Run if : You've finished Phase 3 (``03A`` through ``03F``) and want a
         safe mid-pipeline sweep of ``Audit_Needed`` before you commit
         to ``absolute_zero_sort.py``'s destructive finish.

Difference vs. absolute_zero_sort.py
------------------------------------
- common_sense_sort (this file) moves what it can and STOPS. The
  ``Audit_Needed`` tree is pruned of empty directories but
  ``Unidentified/`` itself remains.
- absolute_zero_sort moves what it can and then ``rmtree``s the entire
  Unidentified tree, losing anything that was not classified.

So the recommended workflow is: run this script first, inspect whatever
is left under ``Audit_Needed/``, tune your hint files until you're happy,
THEN run absolute_zero_sort as the nuclear finale.

Hint file format
----------------
Same as ``absolute_zero_sort.py`` / ``03D_titanium_resort.py``: one JSON
file per language under ``config/language_hints/<Language>.json``
containing ``artists`` (substring list) and optional ``keywords``. See
the docstring of ``absolute_zero_sort.py`` for the full schema.

Language-agnostic
-----------------
No hardcoded language names. The filename of each hint file (minus
``.json``) becomes the target folder name under ``SORTED_ROOT``.
=============================================================================
"""

from __future__ import annotations

import logging

import json
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import config

HINTS_DIR = config._REPO_DIR / "config" / "language_hints"
AUDIT_ROOT = config.UNIDENTIFIED_DIR / "Audit_Needed"

MOVE_EXTENSIONS = {".mp3", ".flac", ".m4a", ".txt"}


@dataclass
class LanguageProfile:
    name: str
    artists: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)


def _load_profiles() -> list[LanguageProfile]:
    profiles: list[LanguageProfile] = []
    if not HINTS_DIR.exists():
        return profiles
    for path in sorted(HINTS_DIR.glob("*.json")):
        if path.parent.name == "examples":
            continue
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            print(f"[warn] bad hint file: {path}")
            continue
        prof = LanguageProfile(name=path.stem)
        if isinstance(raw, list):
            prof.artists = [str(x).lower() for x in raw if x]
        elif isinstance(raw, dict):
            prof.artists = [str(x).lower() for x in raw.get("artists", [])]
            prof.keywords = [str(x).lower() for x in raw.get("keywords", [])]
        profiles.append(prof)
    return profiles


def _classify(artist_name: str, profiles: list[LanguageProfile]) -> str | None:
    lower = artist_name.lower()
    for prof in profiles:
        for needle in prof.artists:
            if needle and needle in lower:
                return prof.name
        for kw in prof.keywords:
            if kw and kw in lower:
                return prof.name
    return None


def common_sense_sort() -> None:
    print("--- Common Sense Sort: hint-driven Audit_Needed sweep ---")
    config.require_music_root()
    config.ensure_dirs()

    if not AUDIT_ROOT.exists():
        print(f"[info] nothing to do — {AUDIT_ROOT} does not exist")
        return

    profiles = _load_profiles()
    if not profiles:
        print(
            f"[warn] no language hint files under {HINTS_DIR}. Skipping.\n"
            f"       Add <Language>.json files and re-run."
        )
        return

    per_language: dict[str, int] = {}
    total_moved = 0
    unclassified = 0

    for artist_dir in AUDIT_ROOT.iterdir():
        if not artist_dir.is_dir():
            continue
        artist_name = artist_dir.name
        target_lang = _classify(artist_name, profiles)
        if target_lang is None:
            unclassified += 1
            continue

        dest_artist_dir = config.SORTED_ROOT / target_lang / artist_name
        dest_artist_dir.mkdir(parents=True, exist_ok=True)

        moved_here = 0
        for root, _dirs, files in os.walk(artist_dir):
            for file in files:
                current_file = Path(root) / file
                if current_file.suffix.lower() not in MOVE_EXTENSIONS:
                    continue
                dest_path = dest_artist_dir / file
                if dest_path.exists():
                    dest_path = dest_path.with_stem(f"{dest_path.stem}_dup")
                try:
                    shutil.move(str(current_file), str(dest_path))
                    moved_here += 1
                except OSError as exc:
                    print(f"  [error] {artist_name}/{file}: {exc}")

        total_moved += moved_here
        per_language[target_lang] = per_language.get(target_lang, 0) + moved_here
        print(f"  [sort] {artist_name} → {target_lang} ({moved_here} files)")

    # Non-destructive prune: remove empty directories left behind under
    # Audit_Needed. Never touches Audit_Needed itself or its parent.
    print("\n[cleanup] pruning empty directories under Audit_Needed...")
    for root, _dirs, _files in os.walk(AUDIT_ROOT, topdown=False):
        root_path = Path(root)
        if root_path == AUDIT_ROOT:
            continue
        try:
            if not any(root_path.iterdir()):
                root_path.rmdir()
        except OSError as exc:
            logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)

    print("\n--- Common Sense Sort complete ---")
    for lang, count in sorted(per_language.items()):
        print(f"  {lang:>15}: {count}")
    print(f"  {'total moved':>15}: {total_moved}")
    print(f"  {'unclassified':>15}: {unclassified}")


if __name__ == "__main__":
    common_sense_sort()
