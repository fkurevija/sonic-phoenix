"""
=============================================================================
Sonic Phoenix — Project Formatter (HISTORICAL / DO NOT RUN)
=============================================================================
Status : HISTORICAL — one-shot bootstrap tool that was used ONCE, very
         early in the project's life, to walk the flat collection of
         original script filenames (``extract_metadata.py``,
         ``shazam_identify.py``, ``polish_and_enrich_v6.py`` …) and
         rename them to their canonical phase-prefixed form
         (``01A_extract_metadata.py``, ``01B_shazam_identify.py``,
         ``04I_polish_and_enrich_v6.py``). It also prepended a short
         archive header to each file.

         All of that work is long since done — every script in this
         directory is ALREADY phase-prefixed, and their canonical
         docstrings are what you are reading in each file now. Running
         this script today would do nothing because every entry in the
         ``SEQUENCE`` table looks up a filename that no longer exists
         (they've all been renamed to their ``XXA_`` form).

         The file is preserved purely as a historical record of the
         script-evolution timeline — the ``SEQUENCE`` constant below
         doubles as a one-line description of every script in the
         pipeline, which is useful context for anyone reading the repo
         cold.

Why keep it then?
-----------------
Two reasons:

1. It's the single most compact description of how each phase was
   built, one line per script, organised in execution order. Reading
   the ``SEQUENCE`` list below gives you a 30-second tour of the whole
   pipeline without having to open every file.
2. If someone ever forks the repo and renames things back to unprefixed
   names to restart the experiment, this script is the reference for
   what the canonical prefixes should be.

It does NOT need credentials, does NOT access the network, and does NOT
modify anything on disk under its current guarded ``main()`` — which
simply prints the table and exits. The original renaming logic is kept
below for archival purposes but is only reachable via an explicit
``--apply`` flag that you should not use.
=============================================================================
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import config

# The exact chronological sequence of script evolution that this
# bootstrap tool was used to lay down. Tuples of:
#   (original_name, new_prefix, phase, one_line_description)
SEQUENCE = [
    ("extract_metadata.py",    "01A_", "Phase 1: Discovery",
     "Initial ID3 tag extraction — failed on junk tags, motivated the Shazam pivot."),
    ("shazam_identify.py",     "01B_", "Phase 1: Discovery",
     "First experimental use of shazamio for acoustic fingerprinting."),
    ("shazam_by_hash.py",      "01C_", "Phase 1: Discovery",
     "Scales Shazam by caching results keyed on SHA-256 of the file."),
    ("shazam_all_files.py",    "01D_", "Phase 1: Discovery",
     "Full 20-way concurrent Shazam pipeline against the whole library."),
    ("test_matching.py",       "01E_", "Phase 1: Discovery",
     "Diagnostics for fuzzy matching on Shazam artist payloads."),

    ("catalog_music.py",       "02A_", "Phase 2: Consolidation",
     "Builds the JSON backbone, classifying by language via langdetect."),
    ("analyze_catalog.py",     "02B_", "Phase 2: Consolidation",
     "Quick analytic pass to spot misaligned tracks before moving them."),
    ("organize_files.py",      "02C_", "Phase 2: Consolidation",
     "Early prototype for moving files into /Sorted/Lang/Artist."),
    ("organize_music.py",      "02D_", "Phase 2: Consolidation",
     "Finalised initial hierarchical language/artist directory build."),

    ("consolidate_by_artist.py", "03A_", "Phase 3: Hierarchical Audit",
     "Merges feature-artists into primary-artist folders (hint-driven)."),
    ("master_audit_sort.py",   "03B_", "Phase 3: Hierarchical Audit",
     "Hint-file-powered audit pass flagging site-branded or orphaned files."),
    ("high_confidence_resort.py", "03C_", "Phase 3: Hierarchical Audit",
     "Re-evaluates low-confidence tracks against the hash catalog."),
    ("titanium_resort.py",     "03D_", "Phase 3: Hierarchical Audit",
     "Final structural enforcement — hard routes every artist to a language."),
    ("scan_remnants.py",       "03E_", "Phase 3: Hierarchical Audit",
     "Sweeps the working directory for unprocessed leftovers."),
    ("reorganize_binary.py",   "03F_", "Phase 3: Hierarchical Audit",
     "Resolves binary/byte-level hash mismatches and merges language groups."),
    ("diagnose_shankar.py",    "03G_", "Phase 3: Hierarchical Audit",
     "Targeted debugger for edge cases in feature-credit parsing."),

    ("enrich_library.py",      "04A_", "Phase 4: Enrichment",
     "Initial conceptual lyrics + art fetcher."),
    ("enrich_library_v2.py",   "04B_", "Phase 4: Enrichment",
     "Iteration adding structured API error handling."),
    ("polish_library.py",      "04C_", "Phase 4: Enrichment",
     "Tightens enrichment bounds and standardises artwork minimums."),
    ("fetch_lyrics.py",        "04D_", "Phase 4: Enrichment",
     "Standalone lyrics API wrapper (historical)."),
    ("art_decorator.py",       "04E_", "Phase 4: Enrichment",
     "Standalone ID3 image embedding helper (historical)."),
    ("deep_art_sync.py",       "04F_", "Phase 4: Enrichment",
     "Forced sync to grab 1000x1000px artwork when the normal pass fails."),
    ("polish_and_enrich.py",   "04G_", "Phase 4: Enrichment",
     "Master enrichment integrating lyrics, art, and metadata."),
    ("polish_and_enrich_v5.py","04H_", "Phase 4: Enrichment",
     "v5 fixing Mutagen save bugs and ID3 version mismatches."),
    ("polish_and_enrich_v6.py","04I_", "Phase 4: Enrichment",
     "CANONICAL enrichment script — bulletproof retry + country rotation."),

    ("repair_json.py",         "05A_", "Phase 5: Cleaning",
     "Fixes trailing commas / corruption in the JSON data stores."),
    ("sanitize_results_json.py","05B_", "Phase 5: Cleaning",
     "Strips junk metadata tags before final migration."),
    ("confidence_auditor.py",  "05C_", "Phase 5: Cleaning",
     "Confidence-scored audit over the classified library."),
    ("force_delete_residue.py","05D_", "Phase 5: Cleaning",
     "Hard-purges site-branded MP3s (destructive)."),
    ("final_cleanup.py",       "05E_", "Phase 5: Cleaning",
     "First-pass directory vacuum / empty-folder removal."),
    ("final_scrub.py",         "05F_", "Phase 5: Cleaning",
     "Removes dead empty folders and garbage fragments."),
    ("final_migration.py",     "05G_", "Phase 5: Cleaning",
     "Moves validated content into the permanent archive."),
    ("final_vacuum.py",        "05H_", "Phase 5: Cleaning",
     "Definitive end-to-end directory sweep for zero remnants."),
    ("finalize_catalog.py",    "05I_", "Phase 5: Cleaning",
     "CANONICAL — locks the master catalog to its final form."),

    ("yt_music_setup.py",      "06A_", "Phase 6: Web APIs",
     "Early YouTube Music auth experiment (historical)."),
    ("spotify_setup.py",       "06B_", "Phase 6: Web APIs",
     "CANONICAL — Spotipy OAuth bootstrap."),
    ("spotify_backup.py",      "06C_", "Phase 6: Web APIs",
     "CANONICAL — JSON snapshot of every Spotify playlist (rollback path)."),
    ("spotify_sync_engine.py", "06D_", "Phase 6: Web APIs",
     "CANONICAL — resumable local-to-Spotify playlist sync."),
    ("spotify_discovery_sync.py","06E_", "Phase 6: Web APIs",
     "CANONICAL — cross-refs local + listen-history for genre Essentials."),
]


def print_table() -> None:
    """Print the canonical phase table to stdout. Read-only."""
    print(f"{'Prefix':<6} {'Phase':<30} {'Script':<32} Description")
    print("-" * 120)
    for filename, prefix, phase, desc in SEQUENCE:
        print(f"{prefix:<6} {phase:<30} {filename:<32} {desc}")


def apply_rename() -> None:
    """DANGEROUS: rename original filenames to their phase-prefixed form.

    This is the original one-shot behaviour of this script and is only
    reachable via the ``--apply`` flag. You should not need it — every
    file in this repo is already phase-prefixed.
    """
    print("--- Applying phase-prefix renames ---")
    repo_dir = config._REPO_DIR
    for filename, prefix, _phase, _desc in SEQUENCE:
        file_path = repo_dir / filename
        if not file_path.exists():
            print(f"[skip] {filename} (already renamed or not present)")
            continue
        new_path = repo_dir / f"{prefix}{filename}"
        os.rename(file_path, new_path)
        print(f"[ok] {filename} → {new_path.name}")
    print("--- Done ---")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Sonic Phoenix project script index (historical).",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Actually perform the original rename (normally a no-op).",
    )
    args = parser.parse_args()

    if args.apply:
        apply_rename()
    else:
        print_table()


if __name__ == "__main__":
    main()
