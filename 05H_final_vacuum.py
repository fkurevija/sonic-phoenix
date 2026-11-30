"""
=============================================================================
Sonic Phoenix — Phase 5H: Zero-remnant vacuum (rescue + extension fix)
=============================================================================
Status : UTILITY — final pass to recover audio files outside SORTED_ROOT.
Run if : 5G has finished but you suspect there are still loose audio
         files lying around with broken extensions, or in folders the
         migration didn't pick up.

What it does
------------
For every file outside ``SORTED_ROOT`` (and outside the safe-listed
project dirs):
1. **Detect audio.** Anything with a known audio extension, OR a
   ``_mp3``-style suffixless file, OR a > 1 MB extensionless binary,
   is treated as candidate audio.
2. **Hash → Shazam lookup.** Compute a 1 MB SHA-256 fingerprint and
   look it up in ``SHAZAM_HASH_RESULTS``. If we have a hit, route the
   file into ``SORTED_ROOT/<UNCLASSIFIED_LANG>/<artist>/<album>/`` (the
   default ``UNCLASSIFIED_LANG`` is "Rescued" — change with
   ``--lang``); otherwise drop it under
   ``UNIDENTIFIED_DIR/Remnants/``.
3. **Extension fix.** Files with no recognised extension are renamed
   to ``<name>.mp3`` on the way in (the rescue is best-effort — if
   they're not actually MP3 the player will tell you).
4. **Empty-folder pruning.** Bottom-up sweep deletes any folders that
   are now empty. Folders that still contain files we didn't recognise
   are reported as ``[BLOCK]`` for manual triage.

This script never deletes audio files. The worst case is that we
re-classify them under "Rescued/Unknown".
=============================================================================
"""

from __future__ import annotations

import logging

import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path

import config

AUDIO_EXTS = config.AUDIO_EXTENSIONS
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".gif"}


def quick_hash(file_path: Path) -> str:
    """Return SHA-256 of the first 1 MB of a file (fast acoustic-ish ID)."""
    h = hashlib.sha256()
    with open(file_path, "rb") as fh:
        h.update(fh.read(1024 * 1024))
    return h.hexdigest()


def final_vacuum(rescue_lang: str) -> None:
    print("--- Phase 5H: Zero-remnant vacuum ---")
    config.require_music_root()
    config.ensure_dirs()

    if config.SHAZAM_HASH_RESULTS.exists():
        try:
            shazam_results = json.loads(
                config.SHAZAM_HASH_RESULTS.read_text(encoding="utf-8")
            )
        except json.JSONDecodeError:
            shazam_results = {}
    else:
        shazam_results = {}

    stats = {"moved": 0, "fixed_ext": 0}
    sorted_root_str = str(config.SORTED_ROOT.resolve())

    for root, dirs, files in os.walk(config.MUSIC_ROOT, topdown=True):
        current_dir = Path(root)
        if str(current_dir.resolve()).startswith(sorted_root_str):
            dirs[:] = []
            continue
        if any(part in config.SKIP_DIRNAMES for part in current_dir.parts):
            dirs[:] = []
            continue
        dirs[:] = [d for d in dirs if d not in config.SKIP_DIRNAMES]

        for file in files:
            file_path = current_dir / file
            ext = file_path.suffix.lower()

            try:
                size = file_path.stat().st_size
            except OSError:
                continue

            is_audio = (
                ext in AUDIO_EXTS
                or file.startswith("_mp3")
                or (ext == "" and size > 1024 * 1024)
            )
            if not is_audio:
                continue

            try:
                h = quick_hash(file_path)
            except OSError as exc:
                print(f"  [warn] hash {file}: {exc}")
                continue

            result = shazam_results.get(h, {})
            if result.get("success"):
                artist = result.get("artist", "Unknown").replace("/", "_")[:40]
                album = result.get("album", "Unknown Album").replace("/", "_")[:40]
                dest_dir = config.SORTED_ROOT / rescue_lang / artist / album
            else:
                dest_dir = config.UNIDENTIFIED_DIR / "Remnants"

            dest_dir.mkdir(parents=True, exist_ok=True)

            new_name = file
            if not any(file.lower().endswith(e) for e in AUDIO_EXTS):
                new_name = f"{file}.mp3"
                stats["fixed_ext"] += 1

            dest_path = dest_dir / new_name
            if dest_path.exists():
                dest_path = dest_dir / f"{h[:8]}_{new_name}"

            try:
                shutil.move(str(file_path), str(dest_path))
                stats["moved"] += 1
                print(f"[RESCUE] {file} -> {dest_path.relative_to(config.SORTED_ROOT)}")
            except OSError as exc:
                print(f"  [warn] move {file}: {exc}")

    # Final pruning
    print("\n[CLEANUP] Pruning empty folders...")
    for root, _dirs, _files in os.walk(config.MUSIC_ROOT, topdown=False):
        current_dir = Path(root)
        if str(current_dir.resolve()).startswith(sorted_root_str):
            continue
        if any(part in config.SKIP_DIRNAMES for part in current_dir.parts):
            continue
        if current_dir == config.MUSIC_ROOT:
            continue
        try:
            contents = os.listdir(root)
        except OSError:
            continue
        if not contents:
            try:
                os.rmdir(root)
                print(f"[CLEAN] {current_dir.relative_to(config.MUSIC_ROOT)}")
            except OSError as exc:
                logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)
        else:
            print(
                f"[BLOCK] {current_dir.relative_to(config.MUSIC_ROOT)} "
                f"contains: {contents[:5]}"
            )

    print("\n--- Vacuum complete ---")
    print(f"  rescued tracks   : {stats['moved']}")
    print(f"  extensions fixed : {stats['fixed_ext']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Final remnant vacuum")
    parser.add_argument(
        "--lang",
        default="Rescued",
        help=(
            "Top-level folder to dump rescued (identified) tracks into. "
            "Defaults to 'Rescued' so they don't pollute the language "
            "classification produced by Phase 2."
        ),
    )
    args = parser.parse_args()
    final_vacuum(rescue_lang=args.lang)


if __name__ == "__main__":
    main()
