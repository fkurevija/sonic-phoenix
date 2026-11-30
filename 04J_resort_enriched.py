"""Resort files *after* enrichment fills album tags.

Phase 2D sorts before 4I enriches, so album-less files land in "Unknown Album".
This phase re-reads tags from disk and moves files into their final
Language/Artist/Album folders. Sidecar artwork/lyrics move with the audio file.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import time
from pathlib import Path

from langdetect import DetectorFactory, detect
from mutagen import File as MutagenFile

import config
import pipeline_utils

DetectorFactory.seed = 0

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


def read_tags(path: Path) -> dict[str, str]:
    tags: dict[str, str] = {}
    try:
        audio = MutagenFile(str(path), easy=True)
        raw = audio.tags if audio is not None else None
        for key in ("artist", "title", "album"):
            value = raw.get(key) if raw else None
            if isinstance(value, list):
                value = value[0] if value else None
            if value:
                tags[key] = str(value).strip()
    except Exception:  # noqa: BLE001
        pass
    return tags


def sanitize(name: str) -> str:
    name = str(name).strip() or "Unknown"
    for char in '<>:"/\\|?*':
        name = name.replace(char, "_")
    return name[:80].strip().rstrip(".") or "Unknown"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry", action="store_true", help="print planned moves only")
    args = parser.parse_args()

    if not config.SORTED_ROOT.exists():
        print(f"[error] {config.SORTED_ROOT} does not exist.")
        return

    moves: list[dict] = []
    stats = {"moved": 0, "already_ok": 0, "failed": 0, "dry": args.dry}

    for root, dirs, files in os.walk(config.SORTED_ROOT):
        dirs[:] = [
            d for d in dirs
            if d not in config.SKIP_DIRNAMES and d != "Unidentified"
        ]
        for filename in files:
            path = Path(root) / filename
            if path.suffix.lower() not in config.AUDIO_EXTENSIONS:
                continue

            try:
                rel_parts = path.relative_to(config.SORTED_ROOT).parts
                language = rel_parts[0] if rel_parts else "English"
            except ValueError:
                language = "English"

            tags = read_tags(path)
            artist = sanitize(tags.get("artist") or "Unknown")
            title = sanitize(tags.get("title") or path.stem)
            album = sanitize(tags.get("album") or "Unknown Album")
            try:
                code = detect(f"{artist} {title}")
                language = LANG_MAP.get(code, code.upper())
            except Exception:  # noqa: BLE001 — keep current folder on failure
                pass
            target = (
                config.SORTED_ROOT
                / language
                / artist
                / album
                / f"{artist} - {title}{path.suffix}"
            )

            if target == path:
                stats["already_ok"] += 1
                continue

            counter = 1
            while target.exists() and target != path:
                target = target.with_name(
                    f"{artist} - {title} ({counter}){path.suffix}"
                )
                counter += 1

            if args.dry:
                print(f"[DRY] {path.name} -> {target}")
                moves.append({"from": str(path), "to": str(target), "dry": True})
                continue

            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                shutil.move(str(path), str(target))
                for extra in path.parent.glob(f"{path.stem}.*"):
                    if extra.suffix.lower() not in config.AUDIO_EXTENSIONS:
                        new_extra = target.with_suffix(extra.suffix)
                        if not new_extra.exists():
                            shutil.move(str(extra), str(new_extra))
                stats["moved"] += 1
                moves.append({"from": str(path), "to": str(target)})
                print(f"[OK] {path.name} -> {target}")
            except Exception as exc:  # noqa: BLE001
                stats["failed"] += 1
                print(f"[FAIL] {path.name}: {exc}")

    report = {"timestamp": time.time(), "stats": stats, "moves": moves}
    pipeline_utils.atomic_write_json(config.DATA_DIR / "resort_log.json", report)
    print(
        f"--- Phase 4J complete: moved={stats['moved']} "
        f"already_ok={stats['already_ok']} failed={stats['failed']} ---"
    )


if __name__ == "__main__":
    main()
