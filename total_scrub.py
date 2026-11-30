"""
=============================================================================
Sonic Phoenix — Total Scrub (DESTRUCTIVE UTILITY)
=============================================================================
Status : DESTRUCTIVE UTILITY — removes every file and folder at the top
         level of ``MUSIC_ROOT`` EXCEPT a whitelist of managed folders
         the pipeline needs. Intended as the final "delete everything
         except the organised library" step after the sort/enrich
         pipeline has produced a finalised ``Sorted/`` tree.
Run if : You have already finalised the library via Phase 5 (``05I``),
         have confirmed the catalog, AND you want to delete every
         remaining scratch folder under your music root. There is NO
         undo. Back up or use version control for anything you care
         about before running this.

What it does
------------
Iterates ``MUSIC_ROOT.iterdir()`` (top-level only, not recursive) and
removes everything whose name is NOT in the protected set:

  * ``Sorted``               — the finalised library
  * ``sonic-phoenix``        — this repo
  * ``.venv`` / ``.venv12``  — Python virtualenvs
  * ``.git`` / ``.agents``   — tooling
  * ``.data``                — pipeline working data (catalog.json etc)
  * ``ffmpeg``               — portable ffmpeg dropped in by the user
  * ``Duplicates_Staging``   — review queue for suspected duplicates

The protected set is derived from ``config.SKIP_DIRNAMES`` plus a few
extras (``Sorted`` and ``.data``) that are not in SKIP_DIRNAMES because
other scripts DO walk them — but which we still want to preserve here.

Read-only files are handled via a ``remove_readonly`` ``onexc`` callback
so Windows attribute bits (``+R``) do not abort the scrub.

Safety
------
- Never touches anything below the top level. Nested files inside a
  protected folder are left entirely alone.
- Never deletes a symlink target — only the link itself.
- Prints what it is about to remove BEFORE removing it so the user can
  Ctrl-C out if something looks wrong.
=============================================================================
"""

from __future__ import annotations

import logging

import os
import shutil
import stat

import config
import pipeline_utils

# The folders we refuse to touch. Union of SKIP_DIRNAMES (which the rest
# of the pipeline already walks around) plus the finalised library and
# the data directory, which SKIP_DIRNAMES does not include.
PROTECTED: set[str] = set(config.SKIP_DIRNAMES) | {
    config.SORTED_ROOT.name,
    config.DATA_DIR.name,
}


def remove_readonly(func, path, _excinfo) -> None:
    """shutil.rmtree onexc handler: clear +R then retry the operation."""
    try:
        os.chmod(path, stat.S_IWRITE)
    except OSError as exc:
        logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)
    func(path)


def total_scrub() -> None:
    pipeline_utils.require_confirm("total_scrub.py")
    print("--- Total Scrub: top-level MUSIC_ROOT cleanup ---")
    config.require_music_root()

    print(f"Music root : {config.MUSIC_ROOT}")
    print(f"Protected  : {sorted(PROTECTED)}")
    print()

    stats = {"deleted_files": 0, "deleted_folders": 0}

    for item in config.MUSIC_ROOT.iterdir():
        if item.name in PROTECTED:
            continue

        print(f"[remove] {item.name}")
        try:
            if item.is_dir() and not item.is_symlink():
                shutil.rmtree(item, onexc=remove_readonly)
                stats["deleted_folders"] += 1
            else:
                try:
                    os.chmod(item, stat.S_IWRITE)
                except OSError as exc:
                    logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)
                item.unlink()
                stats["deleted_files"] += 1
        except OSError as exc:
            print(f"  [error] {item.name}: {exc}")

    print("\n--- Total Scrub complete ---")
    print(f"Folders removed : {stats['deleted_folders']}")
    print(f"Files removed   : {stats['deleted_files']}")
    print(f"{config.MUSIC_ROOT} now contains only managed folders.")


if __name__ == "__main__":
    total_scrub()
