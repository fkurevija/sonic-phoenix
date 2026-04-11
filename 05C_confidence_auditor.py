"""
=============================================================================
Sonic Phoenix — Phase 5C: Confidence-scored language audit
=============================================================================
Status : HISTORICAL — second-iteration auditor that mixes lyric langdetect
         with iTunes artist genre lookups. Superseded by 03D's
         LanguageProfile-based scorer, which uses the same idea with
         configurable per-language weight.
Run if : You want a quick, language-agnostic confidence report on the
         current sort and don't need 03D's per-language tuning.

What it does
------------
For every audio file under ``SORTED_ROOT``:
1. **Lyrics signal.** If a sidecar ``.txt`` exists, run langdetect on the
   first 500 characters and award points to the matching language code.
2. **iTunes genre signal.** Look up the artist on the iTunes Search API
   (cached per-artist) and award points based on the returned
   ``primaryGenreName`` matching one of the configured per-language
   genre lists.
3. Pick the highest-scoring language; ties default to the file's current
   language; no signal at all → "Review Needed".

Configuration
-------------
Genre hint lists live in ``config/language_hints/genres.json`` as
``{"<Language>": ["genre1", "genre2", ...]}``. Example::

    {
      "Hindi"  : ["bollywood", "indian", "ghazal", "filmi", "sufi", "bhangra"],
      "English": ["pop", "rock", "hip-hop", "rap", "metal", "country", "jazz"]
    }

If the file is missing, the script still runs — it just won't earn any
points from the iTunes signal.

Output
------
Writes ``DATA_DIR / confidence_report.json`` with one entry per audited
file (current language, suggested target, contributing reasons).
=============================================================================
"""

from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from pathlib import Path

from langdetect import DetectorFactory, detect_langs

import config

DetectorFactory.seed = 0

GENRE_HINTS_FILE = (
    config._REPO_DIR / "config" / "language_hints" / "genres.json"
)
REPORT_FILE = config.DATA_DIR / "confidence_report.json"


def _load_genre_hints() -> dict[str, set[str]]:
    if not GENRE_HINTS_FILE.exists():
        return {}
    try:
        raw = json.loads(GENRE_HINTS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return {lang: {g.lower() for g in genres} for lang, genres in raw.items()}


def get_artist_info_itunes(artist: str) -> tuple[str, str]:
    """Return ``(primary_genre, country)`` for an artist via the iTunes API."""
    try:
        url = (
            "https://itunes.apple.com/search?"
            f"term={urllib.parse.quote(artist)}&entity=musicArtist&limit=1"
        )
        with urllib.request.urlopen(
            url, timeout=config.NETWORK_TIMEOUT_SECONDS
        ) as response:
            data = json.loads(response.read().decode())
        if data.get("resultCount", 0) > 0:
            res = data["results"][0]
            return (
                res.get("primaryGenreName", "Unknown").lower(),
                res.get("country", "Unknown"),
            )
    except Exception:  # noqa: BLE001
        pass
    return "Unknown", "Unknown"


def audit_library() -> None:
    print("--- Phase 5C: Confidence-scored audit ---")
    config.require_music_root()
    config.ensure_dirs()

    if not config.SORTED_ROOT.exists():
        print(f"[error] {config.SORTED_ROOT} does not exist.")
        return

    genre_hints = _load_genre_hints()
    if not genre_hints:
        print(
            f"[warn] {GENRE_HINTS_FILE} not found — iTunes signal will be skipped."
        )

    audit_log: list[dict] = []
    stats: dict[str, int] = {}
    artist_cache: dict[str, tuple[str, str]] = {}

    for root, dirs, files in os.walk(config.SORTED_ROOT):
        dirs[:] = [d for d in dirs if d not in config.SKIP_DIRNAMES]
        for file in files:
            file_path = Path(root) / file
            if file_path.suffix.lower() not in {".mp3", ".flac", ".m4a"}:
                continue

            scores: dict[str, int] = {}
            reasons: list[str] = []

            # ---- Signal 1: lyrics langdetect ----
            lyric_file = file_path.with_suffix(".txt")
            if lyric_file.exists():
                try:
                    text = lyric_file.read_text(encoding="utf-8")[:500]
                    if len(text) > 20:
                        primary = detect_langs(text)[0]
                        scores[primary.lang] = scores.get(primary.lang, 0) + 10
                        reasons.append(
                            f"Lyrics:{primary.lang}({primary.prob:.2f})"
                        )
                except Exception:  # noqa: BLE001
                    pass

            # ---- Signal 2: iTunes artist genre ----
            try:
                parts = file_path.relative_to(config.SORTED_ROOT).parts
            except ValueError:
                parts = ()
            current_lang = parts[0] if parts else "Unknown"
            artist = parts[1] if len(parts) > 1 else "Unknown"

            if artist not in artist_cache:
                print(f"  [API] {artist}")
                artist_cache[artist] = get_artist_info_itunes(artist)
            genre, country = artist_cache[artist]

            for lang, hints in genre_hints.items():
                if any(h in genre for h in hints):
                    scores[lang] = scores.get(lang, 0) + 5
                    reasons.append(f"Genre→{lang}:{genre}")
                    break

            # ---- Final classification ----
            if scores:
                final_choice = max(scores, key=lambda k: scores[k])
            else:
                final_choice = current_lang or "Review Needed"

            stats[final_choice] = stats.get(final_choice, 0) + 1
            audit_log.append({
                "file": file,
                "current": current_lang,
                "target": final_choice,
                "reasons": ", ".join(reasons),
            })

    REPORT_FILE.write_text(
        json.dumps(audit_log, indent=4), encoding="utf-8"
    )

    print("\n--- Audit summary ---")
    for lang, count in sorted(stats.items(), key=lambda kv: -kv[1]):
        print(f"  {lang}: {count}")
    print(f"\nReport written to {REPORT_FILE}")


if __name__ == "__main__":
    audit_library()
