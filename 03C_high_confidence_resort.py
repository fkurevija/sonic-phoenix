"""
=============================================================================
Sonic Phoenix — Phase 3C: Genre-weighted language re-sort (HISTORICAL)
=============================================================================
Status : HISTORICAL — was the Hindi-vs-English disambiguator in the original
         project. Kept for reference and as a template you can adapt to any
         two-language split.
Run if : You have a language folder that you think contains artists from
         another language (e.g. Bollywood artists accidentally sorted into
         ``English`` because their names are Latin-script).

What it does
------------
For every artist folder inside ``--source`` (default: ``English``):

1. Query the iTunes Search API for that artist and read the primary genre.
2. If the genre contains any keyword from ``--genres``, conclude the artist
   belongs in ``--target`` instead and move all their tracks there.
3. Fall back to NLP language detection on the track's ``.txt`` lyric
   sidecar if iTunes returns nothing useful.

Results are cached in
``<DATA_DIR>/artist_identity_cache.json`` so repeat runs are cheap.

CLI
---
    python 03C_high_confidence_resort.py \
        --source English \
        --target Hindi  \
        --genres bollywood,indian,ghazal,filmi,sufi,bhangra,punjabi

Both ``--source`` and ``--target`` name language folders under
``SORTED_ROOT``. The default values replicate the original Hindi/English
behaviour of the project.
=============================================================================
"""

from __future__ import annotations

import logging

import argparse
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path

from langdetect import DetectorFactory, detect

import config

DetectorFactory.seed = 0

CACHE_FILE = config.DATA_DIR / "artist_identity_cache.json"

# Language codes langdetect might return for the "target" split.
# Tuned for the default Hindi target — override on the CLI if you're using
# this for a different language pair.
TARGET_LANG_CODES = {"hi", "pa", "ur"}


def load_cache() -> dict:
    if CACHE_FILE.exists():
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)
    return {}


def save_cache(cache: dict) -> None:
    config.ensure_dirs()
    with open(CACHE_FILE, "w", encoding="utf-8") as fh:
        json.dump(cache, fh, indent=4)


def get_itunes_genre(artist: str, cache: dict) -> str:
    """Look up an artist's primary iTunes genre, with local caching."""
    if artist in cache:
        return cache[artist]
    try:
        url = (
            "https://itunes.apple.com/search?"
            f"term={urllib.parse.quote(artist)}&entity=musicArtist&limit=1"
        )
        with urllib.request.urlopen(url, timeout=config.NETWORK_TIMEOUT_SECONDS) as resp:
            data = json.loads(resp.read().decode())
        if data.get("resultCount", 0) > 0:
            genre = data["results"][0].get("primaryGenreName", "Unknown").lower()
            cache[artist] = genre
            return genre
    except Exception:  # noqa: BLE001 — network failures → treat as unknown
        pass
    cache[artist] = "unknown"
    return "unknown"


def audit_and_resort(source: str, target: str, genre_keywords: set[str]) -> None:
    source_root = config.SORTED_ROOT / source
    target_root = config.SORTED_ROOT / target

    if not source_root.exists():
        print(f"[error] {source_root} not found.")
        return

    target_root.mkdir(parents=True, exist_ok=True)
    cache = load_cache()
    stats = {"moved_tracks": 0, "classified_artists": 0}

    print(f"--- Phase 3C: {source} → {target} re-sort ---")
    print(f"Genre keywords: {sorted(genre_keywords)}")

    for artist_dir in source_root.iterdir():
        if not artist_dir.is_dir():
            continue

        artist_name = artist_dir.name
        genre = get_itunes_genre(artist_name, cache)
        is_target = any(g in genre.lower() for g in genre_keywords)
        print(f"  [{genre}] {artist_name} → {'TARGET' if is_target else 'keep'}")
        if is_target:
            stats["classified_artists"] += 1

        # Walk the artist subtree.
        for item in list(artist_dir.rglob("*")):
            if not item.is_file():
                continue
            if item.suffix.lower() not in config.AUDIO_EXTENSIONS:
                continue

            track_is_target = is_target

            # Confirm via lyric sidecar if present.
            lyric_file = item.with_suffix(".txt")
            if not track_is_target and lyric_file.exists():
                try:
                    text = lyric_file.read_text(encoding="utf-8", errors="ignore")[:500]
                    if len(text) > 20:
                        if detect(text) in TARGET_LANG_CODES:
                            track_is_target = True
                            print(f"    [LYRIC] {item.name} → TARGET")
                except Exception:  # noqa: BLE001
                    pass

            if not track_is_target:
                continue

            dest_artist_dir = target_root / artist_name
            dest_artist_dir.mkdir(parents=True, exist_ok=True)
            dest = dest_artist_dir / item.name
            if dest.exists():
                dest = dest.with_stem(f"{dest.stem}_dup")
            try:
                os.replace(item, dest)
                if lyric_file.exists():
                    os.replace(lyric_file, dest.with_suffix(".txt"))
                stats["moved_tracks"] += 1
            except Exception as exc:  # noqa: BLE001
                print(f"    [err] {exc}")

    save_cache(cache)

    # Prune empty directories under SORTED_ROOT.
    for root, _dirs, _files in os.walk(config.SORTED_ROOT, topdown=False):
        try:
            if not os.listdir(root):
                os.rmdir(root)
        except OSError as exc:
            logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)

    print(f"\nClassified artists : {stats['classified_artists']}")
    print(f"Tracks moved       : {stats['moved_tracks']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 3C re-sort")
    parser.add_argument("--source", default="English", help="Source language folder")
    parser.add_argument("--target", default="Hindi", help="Target language folder")
    parser.add_argument(
        "--genres",
        default="bollywood,indian,ghazal,filmi,sufi,bhangra,punjabi",
        help="Comma-separated genre keywords that mark a track as belonging to --target",
    )
    args = parser.parse_args()

    config.require_music_root()
    config.ensure_dirs()

    keywords = {g.strip().lower() for g in args.genres.split(",") if g.strip()}
    audit_and_resort(args.source, args.target, keywords)


if __name__ == "__main__":
    main()
