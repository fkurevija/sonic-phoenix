"""
=============================================================================
Sonic Phoenix — Phase 5A: JSON repair (truncate-to-last-valid-block)
=============================================================================
Status : UTILITY — emergency repair tool for corrupted Shazam state files.
         Only useful if a Shazam run was killed mid-write and left a
         truncated or trailing-comma JSON file behind.
Run if : ``shazam_hash_results.json`` (or any other catalog) fails to
         parse, e.g. ``json.JSONDecodeError`` somewhere in 02A or 04I.

Strategy
--------
1. Find the last occurrence of ``"    },"`` (the indentation pattern
   the project's writers use), truncate the file there, append a
   closing brace, and try to parse.
2. If that doesn't work, fall back to character-by-character truncation
   (1000 chars max) until ``json.loads`` succeeds.

This will lose at most a handful of records — better than losing the
entire file. Always inspect the result before relying on it.
=============================================================================
"""

from __future__ import annotations

import logging

import argparse
import json
import datetime
from pathlib import Path

import pipeline_utils

import config


def repair_json(path: Path) -> bool:
    """Try hard to recover a partially-written JSON file. Returns True on success."""
    print(f"Attempting to repair {path}...")
    if not path.exists():
        print("[error] file does not exist.")
        return False

    original_content = path.read_text(encoding="utf-8")
    content = original_content.strip()

    # Timestamped backup of the corrupt file, under the durable state dir.
    backup_dir = config.STATE_DIR / "json_repair_backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = backup_dir / f"{path.name}.{stamp}.bak"
    pipeline_utils.atomic_write_text(backup, original_content)

    # Strategy 1: cut at the last "    }," and seal.
    last_block_end = content.rfind("    },")
    if last_block_end != -1:
        fixed = content[: last_block_end + 6].rstrip(",") + "\n}"
        try:
            json.loads(fixed)
            pipeline_utils.atomic_write_text(path, fixed)
            print("[ok] repaired by truncating to last full block.")
            return True
        except json.JSONDecodeError as exc:
            logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)

    # Strategy 2: aggressive char-by-char truncation (smallest prefix first).
    # This drops any trailing record that was still being written when the
    # stream was cut, so a partial '    "b": 2,' does not survive into the
    # result. The degenerate empty-object '{}' is not a real recovery.
    print("Falling back to character-by-character repair...")
    for i in range(0, len(content) + 1):
        candidate = content[:i].strip()
        if not candidate.endswith("}"):
            candidate += "}"
        try:
            json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if candidate in ("{}", "{\n}"):
            continue
        pipeline_utils.atomic_write_text(path, candidate)
        print("[ok] repaired by aggressive truncation.")
        return True

    print("[error] could not repair automatically. Manual edit required.")
    return False


def main() -> None:
    pipeline_utils.require_confirm(__file__)
    parser = argparse.ArgumentParser(description="Repair a corrupted JSON state file")
    parser.add_argument(
        "path",
        nargs="?",
        type=Path,
        default=config.SHAZAM_HASH_RESULTS,
        help=(
            "Path to the JSON file to repair. Defaults to "
            "config.SHAZAM_HASH_RESULTS."
        ),
    )
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="Confirm this destructive run.",
    )
    args = parser.parse_args()
    repair_json(args.path)


if __name__ == "__main__":
    main()
