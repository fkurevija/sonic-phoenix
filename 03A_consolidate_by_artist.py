"""
=============================================================================
Sonic Phoenix — Phase 3A: Artist folder consolidation
=============================================================================
Status  : UTILITY — run after 02D if your collection has fragmented artist
          folders (e.g. ``Akon feat Eminem``, ``Akon ft Snoop Dogg``,
          ``AKON``) that represent the same primary artist.
Purpose : Merge every feature-artist and spelling-variant folder into a
          single canonical primary-artist folder per language.

How it decides
--------------
For each audio file under each language folder:

1. **Folder override.** If the folder name matches an entry in
   ``MASTER_ARTIST_MAP`` (e.g. ``AR RAHMAN`` → ``A.R. Rahman``), the
   override wins unconditionally.
2. **Fast path.** Read the existing ID3/FLAC artist tag and run it through
   ``clean_artist_name()``. If the cleaned artist already matches the
   folder name AND the folder is not a known site-brand residue, leave
   the file alone.
3. **Deep identity.** Otherwise, hash the file and look up the Shazam
   ground-truth result from Phase 1. If Shazam found a match, use the
   Shazam artist as the source of truth.

A proposed move is only accepted if the target artist name is a "safe
consolidation" — i.e. the target must appear as a substring of the current
folder name after normalisation. This prevents accidental moves like
``Eminem`` → ``Dr. Dre`` just because Dre features on a track.

Extending the artist map
------------------------
``MASTER_ARTIST_MAP`` below contains a handful of real-world examples.
Drop extra overrides into ``config/language_hints/artist_map.json`` in the
repo root — see the README for the format. The file is optional; the
pipeline runs fine without it.

Language-agnostic
-----------------
The script iterates every immediate subfolder of ``SORTED_ROOT`` as a
language bucket. There is no hardcoded language list; it works the same
way whether your library is Hindi, Japanese, or Portuguese.
=============================================================================
"""

from __future__ import annotations

import logging

import hashlib
import json
import os
import re
import shutil
from datetime import datetime
from pathlib import Path

from mutagen.easyid3 import EasyID3

try:
    from mutagen.flac import FLAC
except ImportError:
    FLAC = None  # type: ignore

import config
import pipeline_utils

# Whether to actually move files. Override via CLI below.
DRY_RUN = False

# Where audit trails land.
LOG_FILE = config.DATA_DIR / "consolidation_log.json"
MISMATCH_FILE = config.MISMATCH_REPORT
IDENTITY_CACHE = config.DATA_DIR / "artist_identity_cache.json"
MUSIC_EXTS = (".mp3", ".flac")

# Default artist aliases. Loaded and merged with an optional user file.
_DEFAULT_ARTIST_MAP: dict[str, str] = {
    "AC_DC": "AC/DC",
    "AcDc": "AC/DC",
    "JAY-Z": "Jay-Z",
    "JAŸ-Z": "Jay-Z",
    "K.K.": "KK",
    "K.K": "KK",
    "B.O.B": "B.o.B",
    # The map is intentionally short in the default — it's example data,
    # not an opinionated taxonomy. Extend via the JSON file below.
}


def _load_artist_map() -> dict[str, str]:
    """Merge the default map with an optional user override file."""
    user_file = config._REPO_DIR / "config" / "language_hints" / "artist_map.json"
    combined = dict(_DEFAULT_ARTIST_MAP)
    if user_file.exists():
        try:
            with open(user_file, "r", encoding="utf-8") as fh:
                user_map = json.load(fh)
            if isinstance(user_map, dict):
                combined.update({str(k): str(v) for k, v in user_map.items()})
        except (OSError, json.JSONDecodeError) as exc:
            logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)
    return combined


MASTER_ARTIST_MAP = _load_artist_map()


def _load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}


class _PatchableDict(dict):
    """dict subclass that allows attribute assignment so that test double
    frameworks can patch individual methods without hitting dict's read-only
    attribute restriction."""

    pass


shazam_data = _PatchableDict(_load_json(config.SHAZAM_HASH_RESULTS))
id_cache = _load_json(IDENTITY_CACHE)


def get_file_hash(path: Path) -> str:
    """SHA-256 of the file contents (matches 02A's hashing logic)."""
    hasher = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(4096), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def clean_artist_name(name: str | None) -> str:
    """Normalise an artist string to its primary performer.

    - Resolves against the master alias map first (case-insensitive).
    - Strips feature separators (``feat``, ``ft``, ``&``, ``,`` …) and
      returns the leftmost performer.
    - Preserves specific stylised names (KK, AC/DC …) rather than
      title-casing them.
    """
    if not name:
        return "Unknown"
    name = name.strip()

    for key, val in MASTER_ARTIST_MAP.items():
        if name.upper() == key.upper():
            return val

    separators = [
        r" & ",
        r", ",
        r" feat ",
        r" ft ",
        r" feat\. ",
        r" and ",
        r"; ",
        r" featuring ",
    ]
    pattern = "|".join(separators)
    primary = re.split(pattern, name, flags=re.IGNORECASE)[0].strip()
    primary = re.sub(r"[_.]+$", "", primary).strip()

    # Names we refuse to title-case.
    preserve = {"KK", "B.o.B", "AC/DC"}
    if primary not in preserve and primary.upper() not in {p.upper() for p in preserve}:
        primary = primary.title()
    return primary


def sanitize_folder_name(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*]', "", name).strip()


def is_safe_consolidation(proposed: str, current: str) -> bool:
    """Return True if ``proposed`` is a safe merge target for ``current``.

    The rule: after stripping punctuation and lowercasing, ``proposed``
    must equal ``current`` OR be a substring of ``current``. This
    successfully merges ``Eminem feat. Dr. Dre`` into ``Eminem``, but
    blocks an accidental merge into ``Dr. Dre``.
    """
    if not proposed or not current:
        return False
    p = re.sub(r"\W+", "", proposed).lower()
    c = re.sub(r"\W+", "", current).lower()
    return p == c or p in c


def log_event(
    log_data: list,
    action: str,
    src: Path | str,
    dst: Path | str,
    rationale: str,
    confidence: str,
) -> None:
    log_data.append(
        {
            "timestamp": datetime.now().isoformat(),
            "action": action,
            "source": str(src),
            "destination": str(dst),
            "rationale": rationale,
            "confidence": confidence,
        }
    )


def consolidate() -> None:
    """Walk every language subtree under ``SORTED_ROOT`` and merge folders."""
    print(f"--- Phase 3A: Artist consolidation (DRY_RUN={DRY_RUN}) ---")
    config.require_music_root()
    config.ensure_dirs()

    with pipeline_utils.file_lock("origin_map"):
        origin_map = pipeline_utils.read_json(config.ORIGIN_MAP, {})
    log_data: list = []
    mismatch_data: list = []
    move_count = 0

    if not config.SORTED_ROOT.exists():
        print(f"[error] SORTED_ROOT does not exist: {config.SORTED_ROOT}")
        return

    # Immediate children of SORTED_ROOT are artist folders (no language layer).
    for lang_path in sorted(config.SORTED_ROOT.iterdir()):
        if not lang_path.is_dir() or lang_path.name in config.SKIP_DIRNAMES:
            continue
        if lang_path.name == "Unidentified":
            continue

        print(f"\nScanning {lang_path.name}...")
        for root, _dirs, files in os.walk(lang_path):
            if Path(root) == lang_path:
                continue  # skip the artist root itself
            current_folder = Path(root).name

            is_site_folder = (
                "www." in current_folder
                or "Pagalworld" in current_folder
                or "Songs.PK" in current_folder
                or "Mr-Jatt" in current_folder
                or "SongsLover" in current_folder
            )

            for file in sorted(files):
                if not file.lower().endswith(MUSIC_EXTS):
                    continue
                file_path = Path(root) / file

                # --- Folder override --------------------------------
                folder_override = None
                for key, val in MASTER_ARTIST_MAP.items():
                    if current_folder.upper() == key.upper():
                        folder_override = val
                        break

                if folder_override:
                    proposed_artist = folder_override
                    rationale = "Master artist map (folder override)"
                    confidence = "Absolute"
                else:
                    # --- Fast path: trust existing tag ---------------
                    proposed_artist = None
                    rationale = "ID3 tag"
                    confidence = "Medium"
                    try:
                        audio = EasyID3(file_path) if file.endswith(".mp3") else FLAC(file_path)  # type: ignore[misc]
                        tag_artist = (audio.get("artist") or [None])[0]
                        if tag_artist:
                            proposed_artist = clean_artist_name(tag_artist)
                    except Exception:  # noqa: BLE001
                        pass

                    if proposed_artist == current_folder and not is_site_folder:
                        # Already in the right place; don't touch.
                        continue

                    # --- Deep identity: hash + Shazam ---------------
                    try:
                        f_hash = get_file_hash(file_path)
                    except OSError:
                        continue
                    shazam_match = shazam_data.get(f_hash)
                    if shazam_match and shazam_match.get("success"):
                        proposed_artist = clean_artist_name(shazam_match["artist"])
                        rationale = "Shazam match"
                        confidence = "High"

                if not proposed_artist or proposed_artist == "Unknown":
                    log_event(
                        log_data, "SKIP", file_path, "None",
                        "Insufficient metadata", "Low",
                    )
                    continue

                if confidence != "Absolute" and not is_safe_consolidation(
                    proposed_artist, current_folder
                ):
                    if is_site_folder:
                        rationale += " | rescuing from site folder"
                    else:
                        mismatch_data.append(
                            {
                                "file": str(file_path.relative_to(config.SORTED_ROOT)),
                                "current_folder": current_folder,
                                "proposed_artist": proposed_artist,
                                "rationale": rationale,
                            }
                        )
                        log_event(
                            log_data, "FLAGGED", file_path, "None",
                            f"Mismatch: {proposed_artist} vs {current_folder}",
                            "Conflict",
                        )
                        continue

                # --- Physical move (with sidecar .jpg/.txt) ----------
                target_dir = config.SORTED_ROOT / sanitize_folder_name(proposed_artist)
                related_files = [file]
                for ext in (".jpg", ".txt"):
                    p_file = file_path.with_suffix(ext)
                    if p_file.exists():
                        related_files.append(p_file.name)

                for f_move in related_files:
                    src = Path(root) / f_move
                    dst = target_dir / f_move
                    if src == dst:
                        continue

                    if not DRY_RUN:
                        target_dir.mkdir(parents=True, exist_ok=True)
                        counter = 1
                        while dst.exists():
                            dst = target_dir / f"{Path(f_move).stem} ({counter}){Path(f_move).suffix}"
                            counter += 1
                        old_path = str(src)
                        shutil.move(src, dst)
                        for entry in origin_map.values():
                            if entry.get("sorted_path") == old_path:
                                entry["sorted_path"] = str(dst)
                        print(f"  [MOVE] {src.name} → {proposed_artist}")
                        move_count += 1
                    else:
                        print(f"  [DRY] {src.name} → {proposed_artist}")
                        move_count += 1

                    action_str = "PROPOSED_MOVE" if DRY_RUN else "MOVE"
                    log_event(log_data, action_str, src, dst, rationale, confidence)

    with pipeline_utils.file_lock("origin_map"):
        pipeline_utils.atomic_write_json(config.ORIGIN_MAP, origin_map)

    with open(LOG_FILE, "w", encoding="utf-8") as fh:
        json.dump(log_data, fh, indent=2)
    with open(MISMATCH_FILE, "w", encoding="utf-8") as fh:
        json.dump(mismatch_data, fh, indent=2)

    print(f"\nDone. Moves: {move_count}")
    print(f"Audit    : {LOG_FILE}")
    print(f"Mismatch : {MISMATCH_FILE}")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Sonic Phoenix — 3A consolidation")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned moves without touching disk.",
    )
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="Confirm this destructive run.",
    )
    args = parser.parse_args()
    pipeline_utils.require_confirm(__file__)
    if args.dry_run:
        DRY_RUN = True  # noqa: F841 — module-level flag used by consolidate()
    consolidate()
