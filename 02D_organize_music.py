"""
=============================================================================
Sonic Phoenix — Phase 2D: Master organiser (CANONICAL)
=============================================================================
Status  : CANONICAL — recommended Phase 2 output step.
Purpose : Take the hash catalog (02A) and the Shazam result file (01D) and
          physically move each file into its final home under
          ``<SORTED_ROOT>/<Language>/<Artist>/<Album>/``.

Pipeline order
--------------
For every hash bucket in the catalog:
  1. Look up the Shazam result keyed by hash.
  2. If Shazam succeeded, use its artist/title/album to build the target
     path and write back clean ID3/FLAC/MP4 tags.
  3. If Shazam failed, route the file under ``UNIDENTIFIED_DIR`` instead of
     dropping it — you can retry later without losing the file.
  4. Move every additional copy of that hash into ``DUPLICATES_STAGING``
     under a per-hash subfolder so you can inspect them later.

Language detection
------------------
We feed ``<artist> <title>`` into ``langdetect`` to get an ISO 639-1 code
and look that code up in ``02C_organize_files.LANGUAGE_CODE_TO_NAME``.
Unknown codes fall through to a title-cased version of the raw code — so
the pipeline is truly language-agnostic. A user with an all-Japanese
library will get a ``Japanese/`` folder automatically.

CLI flags
---------
  --watch     Run the organiser continuously, sleeping 10 min between
              passes. Useful while 01D is still churning through Shazam
              lookups in another terminal.
  --dry       Print what WOULD happen without touching disk.

Dependencies
------------
- mutagen
- langdetect
=============================================================================
"""

from __future__ import annotations

import argparse
import json
import shutil
import time
from pathlib import Path

from langdetect import DetectorFactory, detect
from mutagen import File as MutagenFile
from mutagen.id3 import TALB, TIT2, TPE1

import config

# Seed langdetect's RNG so identical inputs always produce identical codes.
# Without this, langdetect will occasionally flip-flop a borderline track
# between two languages on successive runs.
DetectorFactory.seed = 0

# Re-use the comprehensive language map from 02C. We import lazily via
# runtime attribute lookup because the file name starts with a digit and
# cannot be imported via a normal ``from 02C_organize_files import ...``.
# Instead, redeclare the subset we actually need — this keeps 02D a
# standalone entry point.
LANG_MAP: dict[str, str] = {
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


def detect_lang(text: str) -> str:
    """Return a human-readable language name, defaulting to ``Unknown``."""
    try:
        code = detect(text)
        return LANG_MAP.get(code, code.upper())
    except Exception:  # noqa: BLE001 — langdetect raises ad-hoc exceptions
        return "Unknown"


def sanitize_name(name: str | None, max_length: int = 100) -> str:
    """Windows-safe filename sanitiser.

    - Substitutes every character Windows refuses with underscore.
    - Collapses very long "Artist1, Artist2, Artist3, ..." into ``Artist1 et al``.
    - Truncates to ``max_length`` and strips trailing spaces and periods
      (Windows silently rejects both).
    """
    if not name:
        return "Unknown"

    if "," in name and len(name) > max_length:
        parts = [p.strip() for p in name.split(",") if p.strip()]
        if len(parts) > 1:
            name = f"{parts[0]} et al"

    for char in '<>:"/\\|?*':
        name = name.replace(char, "_")

    return name.strip()[:max_length].strip().rstrip(".") or "Unknown"


def read_album(path: Path) -> str | None:
    """Read an existing Album tag so sorting doesn't default to Unknown Album."""
    try:
        audio = MutagenFile(str(path), easy=True)
        tags = audio.tags if audio is not None else None
        value = tags.get("album") if tags else None
        if isinstance(value, list):
            value = value[0] if value else None
        return str(value).strip() if value else None
    except Exception:  # noqa: BLE001 — tags are best-effort
        return None


def tag_file(path: Path, artist: str, title: str, album: str = "Unknown") -> None:
    """Best-effort write of Artist/Title/Album across MP3, FLAC and MP4.

    Silently swallows errors — a failed tag write should NOT block the
    physical move. If tag writing fails on a format we didn't expect, the
    file still lands in the right folder with its original tags intact.
    """
    try:
        audio = MutagenFile(path)
        if audio is None:
            return

        if hasattr(audio, "add_tags"):
            try:
                audio.add_tags()
            except Exception:  # noqa: BLE001 — already has tags
                pass

        suffix = path.suffix.lower()
        if suffix == ".mp3":
            audio.tags.add(TPE1(encoding=3, text=artist))
            audio.tags.add(TIT2(encoding=3, text=title))
            audio.tags.add(TALB(encoding=3, text=album))
        elif suffix == ".flac":
            audio["artist"] = artist
            audio["title"] = title
            audio["album"] = album
        elif suffix in (".m4a", ".mp4"):
            audio["\xa9ART"] = artist
            audio["\xa9nam"] = title
            audio["\xa9alb"] = album

        audio.save()
    except Exception:  # noqa: BLE001 — tag writing is best-effort
        pass


def organize_once(dry_run: bool = False) -> dict | None:
    """Run one pass of the organiser. Returns a stats dict or ``None``."""
    if not config.HASH_CATALOG.exists() or not config.SHAZAM_HASH_RESULTS.exists():
        return None

    try:
        with open(config.HASH_CATALOG, "r", encoding="utf-8") as fh:
            catalog = json.load(fh)
        with open(config.SHAZAM_HASH_RESULTS, "r", encoding="utf-8") as fh:
            shazam_results = json.load(fh)
    except (OSError, json.JSONDecodeError):
        # File is locked (another writer) or mid-write. Retry next cycle.
        return None

    hashes: dict = catalog.get("hashes", {})
    stats = {
        "identified": 0,
        "unidentified": 0,
        "pending": 0,
        "duplicates": 0,
        "failed": 0,
    }

    for h, paths in hashes.items():
        if not paths:
            continue

        if h not in shazam_results:
            stats["pending"] += 1
            continue

        result = shazam_results[h]
        primary = Path(paths[0])
        if not primary.exists():
            continue

        artist = "Unknown"
        title = primary.stem

        # ---- Build target path based on Shazam outcome --------------
        if result.get("success"):
            artist = sanitize_name(result.get("artist", "Unknown Artist"), 40)
            title = sanitize_name(result.get("title", f"Track_{h[:8]}"), 60)
            album = sanitize_name(
                result.get("album") or read_album(primary) or "Unknown Album", 40
            )
            lang = detect_lang(f"{artist} {title}")
            target = (
                config.SORTED_ROOT
                / lang
                / artist
                / album
                / f"{artist} - {title}{primary.suffix}"
            )
            stats["identified"] += 1
        else:
            lang = detect_lang(primary.stem)
            try:
                rel = primary.relative_to(config.MUSIC_ROOT)
                target = config.UNIDENTIFIED_DIR / lang / rel
            except ValueError:
                target = config.UNIDENTIFIED_DIR / lang / primary.name
            stats["unidentified"] += 1

        # ---- Move (or dry-run) --------------------------------------
        if dry_run:
            print(f"[DRY] {primary.name} → {target}", flush=True)
        else:
            if result.get("success"):
                tag_file(
                    primary,
                    result.get("artist", "Unknown"),
                    result.get("title", primary.stem),
                    album,
                )

            # Collision handling: append the first 8 hex of the hash.
            if target.exists():
                if result.get("success"):
                    target = target.parent / f"{artist} - {title} ({h[:8]}){primary.suffix}"
                else:
                    target = target.parent / f"{target.stem} ({h[:8]}){target.suffix}"

            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                shutil.move(str(primary), str(target))
                tag = "[OK UNKNOWN]" if not result.get("success") else "[OK]"
                print(f"{tag} {target.name}", flush=True)
            except Exception as exc:  # noqa: BLE001
                print(f"[FAIL] {primary.name}: {exc}", flush=True)
                stats["failed"] += 1

        # ---- Quarantine duplicate copies ---------------------------
        for extra_str in paths[1:]:
            extra = Path(extra_str)
            if not extra.exists():
                continue
            dup_target = config.DUPLICATES_STAGING / h[:8] / extra.name
            if not dry_run:
                dup_target.parent.mkdir(parents=True, exist_ok=True)
                try:
                    shutil.move(str(extra), str(dup_target))
                except Exception:  # noqa: BLE001
                    pass
            stats["duplicates"] += 1

    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Sonic Phoenix — Phase 2D organiser")
    parser.add_argument(
        "--watch",
        action="store_true",
        help="Loop forever, sleeping 10 minutes between passes.",
    )
    parser.add_argument(
        "--dry",
        action="store_true",
        help="Print planned moves without touching disk.",
    )
    args = parser.parse_args()

    config.require_music_root()
    config.ensure_dirs()

    while True:
        print(f"\n--- {time.strftime('%H:%M:%S')} Organiser pass ---", flush=True)
        stats = organize_once(dry_run=args.dry)
        if stats:
            print(
                f"Summary: {stats['identified']} identified, "
                f"{stats['unidentified']} unidentified, "
                f"{stats['pending']} pending, "
                f"{stats['duplicates']} duplicates, "
                f"{stats['failed']} failed.",
                flush=True,
            )
        else:
            print("[skip] catalog or Shazam results not ready yet.", flush=True)

        if not args.watch:
            break

        print("\nSleeping 10 minutes (Ctrl-C to stop)...", flush=True)
        time.sleep(600)


if __name__ == "__main__":
    main()
