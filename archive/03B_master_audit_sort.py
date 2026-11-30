"""
=============================================================================
Sonic Phoenix — Phase 3B: Audit folder language triage
=============================================================================
Status  : UTILITY — run after 03A if you have a large ``Audit_Needed``
          folder full of artists that still need to be routed to the
          right language subtree.
Purpose : Route every artist folder inside
          ``<UNIDENTIFIED_DIR>/Audit_Needed`` into the language subtree
          whose "hint list" claims that artist.

How the hint lists work
-----------------------
Drop one or more JSON files into ``config/language_hints/`` in this repo
root. Each file is named after the target language (e.g. ``Hindi.json``,
``Spanish.json``, ``Japanese.json``) and contains a flat JSON list of
artist-name substrings that belong to that language::

    [
      "A.R. Rahman",
      "Arijit Singh",
      "Kishore Kumar"
    ]

At runtime this script loads every ``*.json`` file in that directory and
builds a dictionary of ``{"Language": [substrings]}``. For each unsorted
artist folder, it performs a case-insensitive substring match against
each language's hints. The first match wins; folders with no match are
left untouched so the user can curate them manually.

Language-agnostic by construction
---------------------------------
If ``config/language_hints/`` is empty, this script is a no-op. It never
hardcodes any language or artist list. The legacy Hindi/English lists
that shipped with the original project are preserved in
``config/language_hints/examples/`` so users can copy them into their own
hints folder as a starting point.
=============================================================================
"""

from __future__ import annotations

import logging

import json
import os
import shutil
from pathlib import Path

import config

# Where audit-needed artist folders live before triage.
AUDIT_ROOT = config.UNIDENTIFIED_DIR / "Audit_Needed"

# Directory users drop language hint JSON files into.
HINTS_DIR = config._REPO_DIR / "config" / "language_hints"


def _load_hints() -> dict[str, list[str]]:
    """Return ``{language_name: [artist substrings]}`` loaded from disk."""
    hints: dict[str, list[str]] = {}
    if not HINTS_DIR.exists():
        return hints

    for path in sorted(HINTS_DIR.glob("*.json")):
        # Skip the examples subfolder.
        if path.parent.name == "examples":
            continue
        lang = path.stem
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, list):
                hints[lang] = [str(item).lower() for item in data if item]
        except (OSError, json.JSONDecodeError):
            print(f"[warn] Could not read hint file {path}")
    return hints


def _classify(artist_name: str, hints: dict[str, list[str]]) -> str | None:
    """Return the first matching language name, or ``None``."""
    lower = artist_name.lower()
    for lang, needles in hints.items():
        for needle in needles:
            if needle and needle in lower:
                return lang
    return None


def master_audit_sort() -> None:
    print("--- Phase 3B: Audit folder triage ---")
    config.require_music_root()

    if not AUDIT_ROOT.exists():
        print(f"Nothing to do — {AUDIT_ROOT} does not exist.")
        return

    hints = _load_hints()
    if not hints:
        print(
            f"No language hint files found in {HINTS_DIR}.\n"
            f"Drop <Language>.json files there (see README → Phase 3B)."
        )
        return

    print(f"Loaded hints for {len(hints)} language(s): {sorted(hints)}")

    stats = {"moved_files": 0, "classified": 0, "uncertain": 0}

    for artist_dir in AUDIT_ROOT.iterdir():
        if not artist_dir.is_dir():
            continue

        lang = _classify(artist_dir.name, hints)
        if lang is None:
            stats["uncertain"] += 1
            continue

        target_root = config.SORTED_ROOT / lang
        dest_artist_dir = target_root / artist_dir.name
        dest_artist_dir.mkdir(parents=True, exist_ok=True)

        # Flatten everything from the audit subtree into the artist root.
        for root, _dirs, files in os.walk(artist_dir):
            for file in files:
                src = Path(root) / file
                if src.suffix.lower() not in (config.AUDIO_EXTENSIONS | {".txt", ".jpg"}):
                    continue
                dst = dest_artist_dir / file
                if dst.exists():
                    dst = dst.with_stem(f"{dst.stem}_dup")
                try:
                    shutil.move(str(src), str(dst))
                    stats["moved_files"] += 1
                except Exception:  # noqa: BLE001
                    pass

        stats["classified"] += 1
        print(f"  [{lang}] {artist_dir.name}")

    # Prune any empty directories left behind.
    for root, _dirs, _files in os.walk(AUDIT_ROOT, topdown=False):
        try:
            if not os.listdir(root):
                os.rmdir(root)
        except OSError as exc:
            logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)

    print(f"\nClassified artists : {stats['classified']}")
    print(f"Files moved        : {stats['moved_files']}")
    print(f"Uncertain artists  : {stats['uncertain']}")


if __name__ == "__main__":
    master_audit_sort()
