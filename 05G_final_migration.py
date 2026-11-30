"""
=============================================================================
Sonic Phoenix — Phase 5G: Final migration engine
=============================================================================
Status : HISTORICAL — bulk migrate-by-hash routine that uses the SHA-256
         catalog from 02A and the Shazam results from 01D to lay every
         track into ``SORTED_ROOT`` in one shot. Superseded by 02D
         (which is the canonical organiser run during regular pipeline
         use) but kept here as the easiest way to do a one-shot
         re-migration from the catalogs.
Run if : You already have a complete ``catalog.json`` and
         ``shazam_hash_results.json`` and want a fast filesystem rebuild
         from them — for example after pulling new state files from a
         backup.

Pipeline
--------
For each ``hash → [path1, path2, ...]`` entry in the catalog:
1. Look up the Shazam result for that hash. If found:
     * Sanitise artist / title / album (long comma lists collapse to
       "<first> et al"; Windows-illegal chars become ``_``).
     * Detect the language from ``"<artist> <title>"``.
     * Build target path ``SORTED_ROOT/<Lang>/<Artist>/<Album>/<Artist> - <Title>.<ext>``.
   Otherwise put it under ``UNIDENTIFIED_DIR/<Lang>/<original parent>``.
2. Move the primary file (the first path in the hash list) into place,
   first writing canonical ID3 tags via Mutagen.
3. Move every duplicate (paths[1:]) into ``DUPLICATES_STAGING/<hash[:8]>/``
   so the user can review and delete manually — the script never
   deletes audio.
4. Persist a ``movement_mapping.json`` recording every move so the
   migration can be audited or undone.

Supports ``--dry-run`` to print everything without touching disk.
=============================================================================
"""

from __future__ import annotations

import logging

import argparse
import json
import os
import shutil
from pathlib import Path

from langdetect import DetectorFactory, detect
from mutagen import File as MutagenFile
from mutagen.id3 import TALB, TIT2, TPE1

import config

DetectorFactory.seed = 0

MAPPING_FILE = config.DATA_DIR / "movement_mapping.json"

LANG_MAP = {
    "en": "English", "hi": "Hindi", "te": "Telugu", "ta": "Tamil",
    "pa": "Punjabi", "es": "Spanish", "fr": "French", "de": "German",
    "id": "Indonesian", "tr": "Turkish", "ja": "Japanese", "ko": "Korean",
    "ar": "Arabic", "ru": "Russian", "pt": "Portuguese", "it": "Italian",
    "nl": "Dutch",
}


def detect_lang(text: str) -> str:
    try:
        code = detect(text)
        return LANG_MAP.get(code, code.upper())
    except Exception:  # noqa: BLE001
        return "Unknown"


def sanitize_name(name: str | None, max_length: int = 100) -> str:
    if not name:
        return "Unknown"
    if "," in name and len(name) > max_length:
        parts = [p.strip() for p in name.split(",")]
        if len(parts) > 1:
            name = f"{parts[0]} et al"
    for char in '<>:"/\\|?*':
        name = name.replace(char, "_")
    return name.strip()[:max_length].strip().rstrip(".")


def tag_file(path: Path, artist: str, title: str, album: str = "Unknown") -> None:
    """Write canonical ID3 tags before the file is moved."""
    try:
        audio = MutagenFile(path)
        if audio is None:
            return
        if path.suffix.lower() == ".mp3":
            if audio.tags is None:
                audio.add_tags()
            audio.tags.add(TPE1(encoding=3, text=artist))
            audio.tags.add(TIT2(encoding=3, text=title))
            audio.tags.add(TALB(encoding=3, text=album))
            audio.save()
    except Exception:  # noqa: BLE001
        pass


def get_mapping() -> dict:
    if MAPPING_FILE.exists():
        try:
            return json.loads(MAPPING_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}


def save_mapping(mapping: dict) -> None:
    MAPPING_FILE.write_text(json.dumps(mapping, indent=4), encoding="utf-8")


def cleanup_empty_dirs(root_path: Path) -> None:
    for root, _dirs, _files in os.walk(root_path, topdown=False):
        current_dir = Path(root)
        if any(part in config.SKIP_DIRNAMES for part in current_dir.parts):
            continue
        if current_dir == root_path:
            continue
        try:
            if not os.listdir(root):
                os.rmdir(root)
        except OSError as exc:
            logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)


def organize_all(dry_run: bool) -> dict[str, int]:
    config.require_music_root()
    config.ensure_dirs()

    if not config.HASH_CATALOG.exists() or not config.SHAZAM_HASH_RESULTS.exists():
        print("[error] required state files missing (run 02A and 01D first).")
        return {"moved": 0, "duplicates": 0, "errors": 0}

    catalog = json.loads(config.HASH_CATALOG.read_text(encoding="utf-8"))
    shazam_results = json.loads(
        config.SHAZAM_HASH_RESULTS.read_text(encoding="utf-8")
    )

    mapping = get_mapping()
    hashes = catalog.get("hashes", {})
    stats = {"moved": 0, "duplicates": 0, "errors": 0}

    for h, paths in hashes.items():
        if not paths:
            continue

        result = shazam_results.get(h, {})
        primary_path = Path(paths[0])
        if not primary_path.exists():
            continue

        ext = primary_path.suffix or ".mp3"

        is_identified = result.get("success", False)
        if is_identified:
            artist = sanitize_name(result.get("artist", "Unknown Artist"), 40)
            title = sanitize_name(result.get("title", f"Track_{h[:8]}"), 60)
            album = sanitize_name(result.get("album", "Unknown Album"), 40)
            lang = detect_lang(f"{artist} {title}")
            new_name = f"{artist} - {title}{ext}"
            target_base = config.SORTED_ROOT / lang / artist / album
        else:
            lang = detect_lang(primary_path.stem)
            new_name = f"{primary_path.stem}{ext}"
            try:
                rel_path = primary_path.relative_to(config.MUSIC_ROOT)
                target_base = config.UNIDENTIFIED_DIR / lang / rel_path.parent
            except ValueError:
                target_base = config.UNIDENTIFIED_DIR / lang

        target_path = target_base / new_name
        if target_path.exists():
            target_path = target_base / f"{target_path.stem} ({h[:8]}){ext}"

        if dry_run:
            print(f"[DRY] {primary_path.name} -> {target_path}")
        else:
            target_base.mkdir(parents=True, exist_ok=True)
            try:
                if is_identified:
                    tag_file(
                        primary_path,
                        result.get("artist", ""),
                        result.get("title", ""),
                        result.get("album", "Unknown"),
                    )
                shutil.move(str(primary_path), str(target_path))
                stats["moved"] += 1
                mapping[h] = {
                    "original_paths": paths,
                    "final_path": str(target_path),
                    "status": "Identified" if is_identified else "Unidentified",
                    "metadata": result if is_identified else None,
                }
                print(f"[OK] {target_path.name}")
            except OSError as exc:
                print(f"[error] {primary_path.name}: {exc}")
                stats["errors"] += 1

        # Stage duplicates (paths[1:])
        for extra in paths[1:]:
            extra_path = Path(extra)
            if not extra_path.exists():
                continue
            dup_target = config.DUPLICATES_STAGING / h[:8] / extra_path.name
            if not dry_run:
                dup_target.parent.mkdir(parents=True, exist_ok=True)
                try:
                    shutil.move(str(extra_path), str(dup_target))
                except OSError as exc:
                    logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)
            stats["duplicates"] += 1

    if not dry_run:
        save_mapping(mapping)
        cleanup_empty_dirs(config.MUSIC_ROOT)

    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Final migration engine (Phase 5G)")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print intended moves without touching disk",
    )
    args = parser.parse_args()

    print("--- Phase 5G: Final migration ---")
    stats = organize_all(dry_run=args.dry_run)
    print("\n--- Migration complete ---")
    print(f"  moved          : {stats['moved']}")
    print(f"  duplicates     : {stats['duplicates']}")
    print(f"  errors         : {stats['errors']}")
    print(f"  mapping → {MAPPING_FILE}")


if __name__ == "__main__":
    main()
