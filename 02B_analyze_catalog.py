"""
=============================================================================
Sonic Phoenix — Phase 2B: Catalog analytics (read-only)
=============================================================================
Status  : UTILITY — small reporter; safe to run any time after Phase 2A.
Purpose : Print summary stats from the SHA-256 catalog produced by 02A.

Use this to answer:
  - How many audio files did I catalog?
  - How many unique recordings do I actually have?
  - How many duplicate copies can the pipeline save on via hash dedup?

Read-only. Never touches your files.
=============================================================================
"""

from __future__ import annotations

import json

import config


def analyze() -> None:
    if not config.HASH_CATALOG.exists():
        print(f"[error] {config.HASH_CATALOG} not found — run 02A first.")
        return

    with open(config.HASH_CATALOG, "r", encoding="utf-8") as fh:
        data = json.load(fh)

    total_files = len(data.get("files", []))
    hashes = data.get("hashes", {})
    unique_hashes = len(hashes)

    print("--- Phase 2B: Catalog analytics ---")
    print(f"Total files           : {total_files}")
    print(f"Unique by SHA-256     : {unique_hashes}")
    print(f"Duplicate copies      : {total_files - unique_hashes}")
    if total_files:
        rate = 100.0 * (total_files - unique_hashes) / total_files
        print(f"Dup ratio             : {rate:.1f}%")


if __name__ == "__main__":
    analyze()
