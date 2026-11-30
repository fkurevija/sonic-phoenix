"""Phase 5I: finalise the master catalog (no language classification)."""
from __future__ import annotations

import json
from pathlib import Path

import config


def finalize_catalog() -> None:
    print("--- Phase 5I: Finalise master catalog ---")
    config.require_music_root()
    config.ensure_dirs()

    if not config.METADATA_CATALOG.exists():
        print(
            f"[error] {config.METADATA_CATALOG} not found.\n"
            f"        Run 01A_extract_metadata.py first."
        )
        return

    meta_catalog = json.loads(config.METADATA_CATALOG.read_text(encoding="utf-8"))
    shazam_data: dict = {}
    if config.SHAZAM_RESULTS.exists():
        try:
            shazam_data = json.loads(config.SHAZAM_RESULTS.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            shazam_data = {}

    final_catalog: dict[str, dict] = {}

    print("Processing tagged files...")
    for entry in meta_catalog.get("tagged_files", []):
        path = entry["path"]
        meta = entry.get("metadata", {}) or {}
        final_catalog[path] = {
            "artist": meta.get("artist") or "Unknown Artist",
            "title": meta.get("title") or "Unknown Title",
            "album": meta.get("album") or "Unknown Album",
            "source": "ID3",
        }

    print("Processing untagged files...")
    for entry in meta_catalog.get("untagged_files", []):
        path = entry["path"]
        match = shazam_data.get(path) or {}
        if match.get("title"):
            final_catalog[path] = {
                "artist": match.get("artist") or "Unknown Artist",
                "title": match.get("title") or "Unknown Title",
                "album": match.get("album") or "Unknown Album",
                "source": match.get("source", "Shazam"),
            }
        else:
            meta = entry.get("metadata", {}) or {}
            final_catalog[path] = {
                "artist": meta.get("artist") or "Unknown Artist",
                "title": meta.get("title") or Path(path).stem,
                "album": "Unknown Album",
                "source": "Filename_Fallback",
            }

    config.FINAL_CATALOG.write_text(
        json.dumps(final_catalog, indent=4, ensure_ascii=False), encoding="utf-8"
    )

    print(f"\n[ok] {len(final_catalog)} tracks → {config.FINAL_CATALOG}")
    sources: dict[str, int] = {}
    for record in final_catalog.values():
        sources[record["source"]] = sources.get(record["source"], 0) + 1
    print("\nSource distribution:")
    for source, count in sorted(sources.items(), key=lambda kv: -kv[1]):
        print(f"  {source}: {count}")


if __name__ == "__main__":
    finalize_catalog()
