"""
=============================================================================
Sonic Phoenix — Phase 5B: Shazam results sanitiser
=============================================================================
Status : UTILITY — run after a Shazam pass if you want shorter, sortable
         artist/title strings before the migration step. Safe to run any
         number of times; it operates only on already-identified records.
Run if : You want to bound the length of artist/title strings used by
         downstream sorting (Phase 5G migration uses these for folder
         names, so trimming them here keeps the filesystem tidy).

What it does
------------
For every record in ``SHAZAM_HASH_RESULTS`` whose ``"success"`` flag is
true:
- If the artist contains a long comma-separated list of features
  (e.g. "A, B, C, D, E ..."), collapse it to ``"A et al"``.
- Truncate the artist to 40 characters and the title to 60 characters.
- Strip leading/trailing whitespace.

The Shazam API occasionally returns very long names for soundtracks
("Hans Zimmer, John Powell, James Newton Howard, ..."), and Windows path
length limits make those a real problem during migration.
=============================================================================
"""

from __future__ import annotations

import json

import config


def sanitize_string(name: str | None, max_length: int = 50) -> str:
    """Trim and collapse a long comma-separated artist list."""
    if not name:
        return "Unknown"
    if "," in name and len(name) > max_length:
        parts = [p.strip() for p in name.split(",")]
        if len(parts) > 1:
            name = f"{parts[0]} et al"
    return name.strip()[:max_length]


def sanitize_results() -> None:
    print("--- Phase 5B: Shazam results sanitiser ---")
    config.require_music_root()

    if not config.SHAZAM_HASH_RESULTS.exists():
        print(f"[info] {config.SHAZAM_HASH_RESULTS} not found — nothing to do.")
        return

    print(f"Sanitising {config.SHAZAM_HASH_RESULTS}...")
    results = json.loads(config.SHAZAM_HASH_RESULTS.read_text(encoding="utf-8"))

    count = 0
    for _h, data in results.items():
        if not isinstance(data, dict) or not data.get("success"):
            continue

        old_artist = data.get("artist", "")
        old_title = data.get("title", "")

        new_artist = sanitize_string(old_artist, 40)
        new_title = sanitize_string(old_title, 60)

        if new_artist != old_artist or new_title != old_title:
            data["artist"] = new_artist
            data["title"] = new_title
            count += 1

    config.SHAZAM_HASH_RESULTS.write_text(
        json.dumps(results, indent=4), encoding="utf-8"
    )
    print(f"[ok] updated {count} records.")


if __name__ == "__main__":
    sanitize_results()
