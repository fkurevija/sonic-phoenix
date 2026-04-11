"""
=============================================================================
Sonic Phoenix — Phase 2C: Early sorter prototype (HISTORICAL)
=============================================================================
Status : HISTORICAL — first organiser prototype; superseded by
         02D_organize_music.py which handles tags and watch-mode.
Run if : You want to see the minimal sorting algorithm (no ID3 writeback,
         no watch loop). 02D is the recommended path.

What it does
------------
1. Reads the SHA-256 hash catalog from 02A.
2. Reads a curated "final catalog" (user-supplied JSON keyed by file path
   with ``{language, artist, album, title}``). See ``05I_finalize_catalog.py``
   for the canonical way to produce this.
3. For each hash-group:
     - Treats the first path as the keeper.
     - Moves every other copy into ``DUPLICATES_STAGING`` with a hash-prefixed
       filename so nothing gets overwritten.
4. Moves each keeper into::

       <SORTED_ROOT>/<Language>/<Artist>/<Album>/<Artist> - <Title>.<ext>

Language codes returned by ``langdetect`` are expanded to human-readable
names via ``LANGUAGE_CODE_TO_NAME``.

Safety
------
- NEVER deletes anything. Duplicates land in the staging folder.
- Cross-device moves fall back to copy+remove automatically (``shutil.move``).
- Filename collisions get a numeric suffix rather than clobbering.
=============================================================================
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import config

# ISO 639-1 language codes returned by langdetect → human folder names.
# This is the superset of languages langdetect can emit. Unlisted codes fall
# through to ``code.title()`` so nothing is ever silently dropped.
LANGUAGE_CODE_TO_NAME: dict[str, str] = {
    "af": "Afrikaans",
    "ar": "Arabic",
    "bg": "Bulgarian",
    "bn": "Bengali",
    "ca": "Catalan",
    "cs": "Czech",
    "cy": "Welsh",
    "da": "Danish",
    "de": "German",
    "el": "Greek",
    "en": "English",
    "es": "Spanish",
    "et": "Estonian",
    "fa": "Persian",
    "fi": "Finnish",
    "fr": "French",
    "gu": "Gujarati",
    "he": "Hebrew",
    "hi": "Hindi",
    "hr": "Croatian",
    "hu": "Hungarian",
    "id": "Indonesian",
    "it": "Italian",
    "ja": "Japanese",
    "kn": "Kannada",
    "ko": "Korean",
    "lt": "Lithuanian",
    "lv": "Latvian",
    "mk": "Macedonian",
    "ml": "Malayalam",
    "mr": "Marathi",
    "ne": "Nepali",
    "nl": "Dutch",
    "no": "Norwegian",
    "pa": "Punjabi",
    "pl": "Polish",
    "pt": "Portuguese",
    "ro": "Romanian",
    "ru": "Russian",
    "sk": "Slovak",
    "sl": "Slovenian",
    "so": "Somali",
    "sq": "Albanian",
    "sv": "Swedish",
    "sw": "Swahili",
    "ta": "Tamil",
    "te": "Telugu",
    "th": "Thai",
    "tl": "Tagalog",
    "tr": "Turkish",
    "uk": "Ukrainian",
    "ur": "Urdu",
    "vi": "Vietnamese",
    "zh-cn": "Chinese",
    "zh-tw": "Chinese",
    "Unknown": "Unknown",
}


# Characters Windows (and most POSIX filesystems via Samba) reject in names.
_ILLEGAL_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def clean_name(name: str | None) -> str:
    """Strip filesystem-illegal characters and trailing dots/spaces.

    Returns ``"Unknown"`` for empty inputs so callers never end up with an
    empty path segment like ``Sorted/English//Title.mp3``.
    """
    if not name:
        return "Unknown"
    cleaned = _ILLEGAL_CHARS.sub("", str(name)).strip().rstrip(".")
    return cleaned or "Unknown"


def organize() -> None:
    """Run the hash-dedup + final-catalog sort."""
    print("--- Phase 2C: Early organiser (historical) ---")
    config.require_music_root()
    config.ensure_dirs()

    if not config.HASH_CATALOG.exists():
        print(f"[error] {config.HASH_CATALOG} not found — run 02A first.")
        return
    if not config.FINAL_CATALOG.exists():
        print(
            f"[error] {config.FINAL_CATALOG} not found — run 05I first, or "
            f"supply your own curated catalog at that path."
        )
        return

    with open(config.HASH_CATALOG, "r", encoding="utf-8") as fh:
        hash_catalog = json.load(fh)
    with open(config.FINAL_CATALOG, "r", encoding="utf-8") as fh:
        final_catalog = json.load(fh)

    # ---- Step 1: quarantine bit-identical duplicates --------------------
    print("Step 1: quarantining strict duplicates...")
    hashes: dict = hash_catalog.get("hashes", {})
    files_to_organize: set[str] = set()
    duplicates_moved = 0

    for file_hash, file_paths in hashes.items():
        if not file_paths:
            continue

        primary = Path(file_paths[0])
        files_to_organize.add(str(primary))

        for dup_str in file_paths[1:]:
            dup = Path(dup_str)
            if not dup.exists():
                continue
            safe_name = f"{file_hash[:8]}_{dup.name}"
            shutil.move(str(dup), str(config.DUPLICATES_STAGING / safe_name))
            duplicates_moved += 1

    print(f"  moved {duplicates_moved} duplicate copies to "
          f"{config.DUPLICATES_STAGING}")

    # ---- Step 2: move each keeper into the sorted hierarchy -------------
    print("Step 2: restructuring the master library...")
    organized = 0
    errors = 0

    for file_path_str in files_to_organize:
        source = Path(file_path_str)
        if not source.exists():
            continue

        meta = final_catalog.get(file_path_str, {})
        raw_lang = str(meta.get("language", "Unknown")).lower()
        language = LANGUAGE_CODE_TO_NAME.get(raw_lang, raw_lang.title() or "Unknown")
        artist = clean_name(meta.get("artist", "Unknown Artist"))
        album = clean_name(meta.get("album", "Unknown Album"))
        title = clean_name(meta.get("title", source.stem))

        target_dir = config.SORTED_ROOT / language / artist / album
        target_dir.mkdir(parents=True, exist_ok=True)

        dest = target_dir / f"{artist} - {title}{source.suffix}"
        counter = 1
        while dest.exists():
            dest = target_dir / f"{artist} - {title} ({counter}){source.suffix}"
            counter += 1

        try:
            shutil.move(str(source), str(dest))
            organized += 1
        except Exception as exc:  # noqa: BLE001
            print(f"  [error] {source.name}: {exc}")
            errors += 1

    print(f"\nDone: {organized} organised, {errors} errors.")


if __name__ == "__main__":
    organize()
