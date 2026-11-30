"""
=============================================================================
Sonic Phoenix — Phase 5D: Force-delete the Unidentified residue
=============================================================================
Status : DESTRUCTIVE UTILITY — DELETES the entire ``UNIDENTIFIED_DIR``
         tree. Run this only if you have inspected the contents and
         decided you don't want to keep them.
Run if : You're confident the Phase 1–3 sorters caught everything you
         care about, and the leftover Unidentified bucket is just noise
         you want gone before publishing the final library.

Behaviour
---------
1. Recursively deletes ``UNIDENTIFIED_DIR``, clearing read-only flags
   on Windows so a single locked file can't abort the whole purge.
2. Walks the rest of ``SORTED_ROOT`` and prints a per-language census
   so you can sanity-check the totals after the purge.

This script does NOT touch anything outside ``UNIDENTIFIED_DIR``. The
delete is one ``shutil.rmtree`` call, after which control returns to
the census routine.

Reading this file is the safest way to understand exactly what gets
removed before you run it.
=============================================================================
"""

from __future__ import annotations

import logging

import os
import shutil
import stat
from pathlib import Path

import config
import pipeline_utils


def remove_readonly(func, path, _excinfo):
    """``shutil.rmtree`` ``onerror`` callback that clears the read-only bit."""
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except OSError as exc:
        logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)


def force_delete_unidentified() -> None:
    pipeline_utils.require_confirm("05D_force_delete_residue.py")
    print("--- Phase 5D: Force-delete Unidentified residue ---")
    config.require_music_root()

    if config.UNIDENTIFIED_DIR.exists():
        try:
            shutil.rmtree(config.UNIDENTIFIED_DIR, onerror=remove_readonly)
            print(f"[ok] deleted {config.UNIDENTIFIED_DIR}")
        except OSError as exc:
            print(f"[error] {exc}")
    else:
        print(f"[info] {config.UNIDENTIFIED_DIR} already gone.")

    # ---- Final per-language census ----
    print("\n--- Final census ---")
    if not config.SORTED_ROOT.exists():
        return

    total = 0
    for lang_dir in sorted(config.SORTED_ROOT.iterdir()):
        if not lang_dir.is_dir() or lang_dir.name in config.SKIP_DIRNAMES:
            continue
        count = 0
        for _root, _dirs, files in os.walk(lang_dir):
            for f in files:
                if Path(f).suffix.lower() in config.AUDIO_EXTENSIONS:
                    count += 1
        total += count
        print(f"  {lang_dir.name}: {count}")
    print(f"\n  total: {total}")


if __name__ == "__main__":
    force_delete_unidentified()
