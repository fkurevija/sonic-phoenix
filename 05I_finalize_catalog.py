"""
=============================================================================
Sonic Phoenix — Phase 5I: Finalise the master catalog (CANONICAL)
=============================================================================
Status : CANONICAL — this is the script that emits the final, locked,
         read-only ``final_catalog.json`` snapshot of the library.
Run if : Phase 1 (extraction) and Phase 4 (enrichment) are both complete
         and you want a single JSON document describing every track:
         artist, title, album, language, and which signal produced it.

What it does
------------
1. Loads ``METADATA_CATALOG`` (output of 01A — files split into
   ``tagged_files`` and ``untagged_files`` based on whether their ID3
   tags were intact).
2. For tagged files, takes the ID3 metadata as canonical and runs
   langdetect on ``"<artist> <title> <album>"`` to assign a language.
3. For untagged files, looks the path up in the Shazam results
   (``SHAZAM_RESULTS``) — if Shazam identified it, that wins; otherwise
   the partial extracted metadata is kept and the filename is used as
   a last-ditch fallback.
4. Writes one record per track to ``FINAL_CATALOG``::

       {
         "<absolute path>": {
           "artist"  : "...",
           "title"   : "...",
           "album"   : "...",
           "language": "English",   # or any other ISO-mapped name
           "source"  : "ID3" | "Shazam" | "Filename_Fallback"
         },
         ...
       }

5. Prints a per-language census so you can sanity-check the result.

The catalog is intentionally a simple flat dict keyed by filesystem
path so downstream tools (Phase 6 Spotify sync, library importers,
analytics) only have to read one file.

Language map
------------
The Latin → human-readable language map covers the languages most
commonly seen in personal libraries. Anything langdetect returns that
isn't in the map gets passed through in upper case (so a Tagalog song
shows up as ``"TL"`` rather than vanishing). Edit ``LANGUAGE_MAP`` if
you want better friendly names for additional languages.
=============================================================================
"""

from __future__ import annotations

import json
from pathlib import Path

from langdetect import DetectorFactory, detect
from langdetect.lang_detect_exception import LangDetectException

import config

DetectorFactory.seed = 0

LANGUAGE_MAP: dict[str, str] = {
    "en": "English", "hi": "Hindi", "es": "Spanish", "ro": "Romanian",
    "fr": "French", "de": "German", "it": "Italian", "pt": "Portuguese",
    "ja": "Japanese", "ko": "Korean", "ta": "Tamil", "te": "Telugu",
    "mr": "Marathi", "bn": "Bengali", "ur": "Urdu", "pa": "Punjabi",
    "gu": "Gujarati", "kn": "Kannada", "ml": "Malayalam", "ne": "Nepali",
    "ar": "Arabic", "ru": "Russian", "tr": "Turkish", "nl": "Dutch",
    "sv": "Swedish", "no": "Norwegian", "da": "Danish", "fi": "Finnish",
    "el": "Greek", "he": "Hebrew", "th": "Thai", "vi": "Vietnamese",
    "id": "Indonesian", "tl": "Tagalog", "sw": "Swahili",
    "zh-cn": "Chinese", "zh-tw": "Chinese",
}


def detect_language(text: str) -> str:
    """Return a friendly language name, or ``"Unknown"`` for empty/short input."""
    if not text or not text.strip():
        return "Unknown"
    try:
        code = detect(text)
        return LANGUAGE_MAP.get(code, code.upper())
    except LangDetectException:
        return "Unknown"


def finalize_catalog() -> None:
    print("--- Phase 5I: Finalise master catalog ---")
    config.require_music_root()
    config.ensure_dirs()

    if not config.METADATA_CATALOG.exists():
        print(
            f"[error] {config.METADATA_CATALOG} not found.\n"
            f"        Run 01A_extract_metadata.py first."
        )
        return

    meta_catalog = json.loads(
        config.METADATA_CATALOG.read_text(encoding="utf-8")
    )

    shazam_data: dict = {}
    if config.SHAZAM_RESULTS.exists():
        try:
            shazam_data = json.loads(
                config.SHAZAM_RESULTS.read_text(encoding="utf-8")
            )
        except json.JSONDecodeError:
            shazam_data = {}

    final_catalog: dict[str, dict] = {}

    # ---- 1. Tagged files: ID3 wins ----
    print("Processing tagged files...")
    for entry in meta_catalog.get("tagged_files", []):
        path = entry["path"]
        meta = entry.get("metadata", {}) or {}
        artist = meta.get("artist") or "Unknown Artist"
        title = meta.get("title") or "Unknown Title"
        album = meta.get("album") or "Unknown Album"

        final_catalog[path] = {
            "artist": artist,
            "title": title,
            "album": album,
            "language": detect_language(f"{artist} {title} {album}"),
            "source": "ID3",
        }

    # ---- 2. Untagged files: Shazam → filename fallback ----
    print("Processing untagged files...")
    for entry in meta_catalog.get("untagged_files", []):
        path = entry["path"]
        match = shazam_data.get(path) or {}

        if match.get("title"):
            artist = match.get("artist") or "Unknown Artist"
            title = match.get("title") or "Unknown Title"
            final_catalog[path] = {
                "artist": artist,
                "title": title,
                "album": "Unknown Album",
                "language": detect_language(f"{artist} {title}"),
                "source": "Shazam",
            }
        else:
            meta = entry.get("metadata", {}) or {}
            artist = meta.get("artist") or "Unknown Artist"
            title = meta.get("title") or Path(path).stem
            final_catalog[path] = {
                "artist": artist,
                "title": title,
                "album": "Unknown Album",
                "language": detect_language(f"{artist} {title}"),
                "source": "Filename_Fallback",
            }

    config.FINAL_CATALOG.write_text(
        json.dumps(final_catalog, indent=4, ensure_ascii=False),
        encoding="utf-8",
    )

    # ---- 3. Census ----
    print(f"\n[ok] {len(final_catalog)} tracks → {config.FINAL_CATALOG}")

    lang_counts: dict[str, int] = {}
    for record in final_catalog.values():
        lang_counts[record["language"]] = lang_counts.get(record["language"], 0) + 1

    print("\nLanguage distribution:")
    for lang, count in sorted(lang_counts.items(), key=lambda kv: -kv[1]):
        print(f"  {lang}: {count}")


if __name__ == "__main__":
    finalize_catalog()
