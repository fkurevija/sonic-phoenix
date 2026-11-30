"""
=============================================================================
Sonic Phoenix — Phase 4C: Language folder consolidator + census
=============================================================================
Status : UTILITY — run any time you want to collapse stray ISO-code folders
         (e.g. ``hi/``, ``pa/``, ``zh-cn/``) into their full human-readable
         names, then print a per-language file census.

Behaviour
---------
For every immediate child of ``SORTED_ROOT``:
  - If the folder name is a known ISO 639-1 / langdetect code, rename it
    to the full language name from ``ISO_TO_NAME`` below. If the target
    folder already exists, merge the contents instead of renaming.
  - Otherwise leave it alone.

After the rename pass the script walks every language folder and prints a
count of audio (and sidecar) files, plus a summary of the
``DUPLICATES_STAGING`` area.

This script is safe to run repeatedly — renaming an already-canonical
folder is a no-op.
=============================================================================
"""

from __future__ import annotations

import logging

import os
import shutil
from pathlib import Path

import config

ISO_TO_NAME: dict[str, str] = {
    "af": "Afrikaans", "ar": "Arabic", "bg": "Bulgarian", "bn": "Bengali",
    "ca": "Catalan", "cs": "Czech", "cy": "Welsh", "da": "Danish",
    "de": "German", "el": "Greek", "en": "English", "es": "Spanish",
    "et": "Estonian", "fa": "Persian", "fi": "Finnish", "fr": "French",
    "gu": "Gujarati", "he": "Hebrew", "hi": "Hindi", "hr": "Croatian",
    "hu": "Hungarian", "id": "Indonesian", "it": "Italian", "ja": "Japanese",
    "kn": "Kannada", "ko": "Korean", "lt": "Lithuanian", "lv": "Latvian",
    "mk": "Macedonian", "ml": "Malayalam", "mr": "Marathi", "ne": "Nepali",
    "nl": "Dutch", "no": "Norwegian", "pa": "Punjabi", "pl": "Polish",
    "pt": "Portuguese", "ro": "Romanian", "ru": "Russian", "sk": "Slovak",
    "sl": "Slovenian", "so": "Somali", "sq": "Albanian", "sv": "Swedish",
    "sw": "Swahili", "ta": "Tamil", "te": "Telugu", "th": "Thai",
    "tl": "Tagalog", "tr": "Turkish", "uk": "Ukrainian", "ur": "Urdu",
    "vi": "Vietnamese", "zh-cn": "Chinese", "zh-tw": "Chinese",
}


def _move_contents(src: Path, dst: Path) -> None:
    """Merge ``src`` into ``dst`` recursively, then remove the empty ``src``."""
    for sub in list(src.iterdir()):
        target = dst / sub.name
        try:
            if target.exists() and sub.is_dir() and target.is_dir():
                _move_contents(sub, target)
                try:
                    sub.rmdir()
                except OSError as exc:
                    logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)
            else:
                shutil.move(str(sub), str(target))
        except Exception as exc:  # noqa: BLE001
            print(f"  [warn] merge {sub}: {exc}")
    try:
        src.rmdir()
    except OSError as exc:
        logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)


def polish_library() -> None:
    print("--- Phase 4C: Language folder polish + census ---")
    config.require_music_root()

    if not config.SORTED_ROOT.exists():
        print(f"[error] {config.SORTED_ROOT} not found.")
        return

    # ---- Step 1: rename/merge ISO-coded folders ----
    for item in list(config.SORTED_ROOT.iterdir()):
        if not item.is_dir() or item.name in config.SKIP_DIRNAMES:
            continue

        iso = item.name.lower()
        if iso not in ISO_TO_NAME:
            continue

        target = config.SORTED_ROOT / ISO_TO_NAME[iso]
        if target == item:
            continue

        print(f"[POLISH] {item.name} → {target.name}")
        if target.exists():
            _move_contents(item, target)
        else:
            try:
                item.rename(target)
            except OSError as exc:
                print(f"  [warn] rename failed: {exc}")

    # ---- Step 2: census ----
    print("\n--- Census ---")
    total_sorted = 0
    report: list[str] = []
    for lang_dir in sorted(config.SORTED_ROOT.iterdir()):
        if not lang_dir.is_dir():
            continue
        count = sum(len(files) for _root, _dirs, files in os.walk(lang_dir))
        total_sorted += count
        report.append(f"  [{lang_dir.name}]: {count} files")

    for line in report:
        print(line)

    duplicate_count = 0
    if config.DUPLICATES_STAGING.exists():
        duplicate_count = sum(
            len(files) for _root, _dirs, files in os.walk(config.DUPLICATES_STAGING)
        )

    print(f"\nSorted files     : {total_sorted}")
    print(f"Duplicates staged: {duplicate_count}")
    print(f"Grand total      : {total_sorted + duplicate_count}")


if __name__ == "__main__":
    polish_library()
