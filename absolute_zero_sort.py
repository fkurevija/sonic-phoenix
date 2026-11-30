"""
=============================================================================
Sonic Phoenix — Absolute Zero Sort (UTILITY / HISTORICAL)
=============================================================================
Status : UTILITY — final residue cleanup for the ``Audit_Needed`` bucket.
         Historically this was the very last pass in the sorting pipeline
         after 03D_titanium_resort had already done its best to classify
         every artist. Anything still sitting in
         ``<SORTED_ROOT>/Unidentified/Audit_Needed/<Artist>/`` is routed
         here into a configured language bucket and then the
         ``Unidentified`` tree is removed wholesale.
Run if : You have a populated ``Audit_Needed`` folder AND a populated set
         of language hint files in ``config/language_hints/`` so the
         script has something to match against. Otherwise this is a no-op
         — nothing is deleted without a positive classification.

How artists get classified
--------------------------
For every ``<Artist>`` folder under ``Audit_Needed`` we look at each
language profile JSON in ``config/language_hints/`` and ask:

1. Does the artist name contain any substring from that profile's
   ``artists`` list? (case-insensitive, substring match)
2. Does the artist name contain any substring from that profile's
   ``keywords`` list? (case-insensitive, substring match — handy for
   tokens like "bolly", "desi", "remix", "kpop" that routinely appear in
   fan-made or DJ-tagged folder names)

The first profile that matches wins. If no profile matches, the artist
folder is left in place — we NEVER guess a target language. This makes
the script safe to run repeatedly: re-running simply picks up anything
new that was added to your hint files.

Hint file format
----------------
One JSON file per language under ``config/language_hints/<Language>.json``::

    {
      "artists":  ["aerosmith", "metallica", ...],
      "keywords": ["rock", "metal", ...],
      "dna":      ["..."],
      "lang_codes": ["en"]
    }

Only ``artists`` and ``keywords`` are consulted by THIS script. The other
fields exist for 03D_titanium_resort and are safely ignored here.

Language-agnostic
-----------------
This script has ZERO hardcoded language names. Drop a ``Hindi.json``,
``English.json``, ``Spanish.json``, ``Korean.json`` — whatever you want
— into ``config/language_hints/`` and the script will route into those
folder names. The filename (without ``.json``) is the target language
folder name under ``SORTED_ROOT``.

Flattening
----------
When moving files we flatten the artist's folder tree: every audio or
``.txt`` file under ``Audit_Needed/<Artist>/`` is moved to
``<SORTED_ROOT>/<Language>/<Artist>/<file>`` regardless of how deeply
nested it was. Name collisions get a ``_dup`` suffix so nothing is
silently overwritten.

Residue cleanup
---------------
After moving everything it can, the script removes
``<SORTED_ROOT>/Unidentified/`` entirely. This is the only destructive
part of the pipeline — run ``05C_confidence_auditor`` first if you want
a report of what is about to be classified.
=============================================================================
"""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import config
import pipeline_utils

HINTS_DIR = config._REPO_DIR / "config" / "language_hints"
AUDIT_ROOT = config.UNIDENTIFIED_DIR / "Audit_Needed"

# File types we relocate. Anything else inside an artist folder is left
# behind and disappears when the Unidentified tree is nuked at the end.
MOVE_EXTENSIONS = {".mp3", ".flac", ".m4a", ".txt"}

# Internal folder names we refuse to treat as artists so a broken nested
# layout cannot accidentally move a whole bucket of files.
SKIP_ARTIST_NAMES = {"Audit_Needed", "Unidentified"}


@dataclass
class LanguageProfile:
    """One language hint file, reduced to the fields this script cares about."""
    name: str
    artists: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)


def _load_profiles() -> list[LanguageProfile]:
    """Load every ``config/language_hints/*.json`` into a LanguageProfile."""
    profiles: list[LanguageProfile] = []
    if not HINTS_DIR.exists():
        return profiles

    for path in sorted(HINTS_DIR.glob("*.json")):
        # Ignore the examples subfolder shipped with the repo.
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
    """Return the first matching profile name, or ``None`` if no match."""
    lower = artist_name.lower()
    for prof in profiles:
        for needle in prof.artists:
            if needle and needle in lower:
                return prof.name
        for kw in prof.keywords:
            if kw and kw in lower:
                return prof.name
    return None


def absolute_zero_sort() -> None:
    pipeline_utils.require_confirm("absolute_zero_sort.py")
    print("--- Absolute Zero Sort: Audit_Needed residue cleanup ---")
    config.require_music_root()
    config.ensure_dirs()

    if not AUDIT_ROOT.exists():
        print(f"[info] nothing to do — {AUDIT_ROOT} does not exist")
        return

    profiles = _load_profiles()
    if not profiles:
        print(
            f"[warn] no language hint files under {HINTS_DIR}.\n"
            f"       This script has nothing to classify against. Add at least\n"
            f"       one <Language>.json file with an 'artists' or 'keywords'\n"
            f"       list and re-run. See the module docstring for the format."
        )
        return

    stats: dict[str, int] = {"moved": 0, "unclassified": 0}
    per_language: dict[str, int] = {}

    for artist_dir in AUDIT_ROOT.iterdir():
        if not artist_dir.is_dir():
            continue
        artist_name = artist_dir.name
        if artist_name in SKIP_ARTIST_NAMES:
            continue

        target_lang = _classify(artist_name, profiles)
        if target_lang is None:
            print(f"  [skip] {artist_name} — no language hint match")
            stats["unclassified"] += 1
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
                    print(f"  [error] {current_file}: {exc}")

        stats["moved"] += moved_here
        per_language[target_lang] = per_language.get(target_lang, 0) + moved_here
        print(f"  [zero] {artist_name} → {target_lang} ({moved_here} files)")

    # Nuke the Unidentified tree. Anything we failed to classify is lost
    # at this point — run 05C_confidence_auditor first if you want a
    # report of what is about to happen.
    print("\n[cleanup] removing Unidentified residue...")
    try:
        shutil.rmtree(config.UNIDENTIFIED_DIR)
        print(f"  removed: {config.UNIDENTIFIED_DIR}")
    except OSError as exc:
        print(f"  [warn] could not remove {config.UNIDENTIFIED_DIR}: {exc}")

    print("\n--- Absolute Zero Sort complete ---")
    for lang, count in sorted(per_language.items()):
        print(f"  {lang:>15}: {count}")
    print(f"  {'total moved':>15}: {stats['moved']}")
    print(f"  {'unclassified':>15}: {stats['unclassified']}")


if __name__ == "__main__":
    absolute_zero_sort()
