"""
=============================================================================
Sonic Phoenix — Phase 3D: Titanium multi-signal re-sort (CROWN JEWEL)
=============================================================================
Status  : CANONICAL — the final structural enforcer.
Purpose : Walk every sorted file and route it into the correct language
          subtree using a 4-tier decision hierarchy.

Hierarchy of truth
------------------
For each track we evaluate these signals in order and stop at the first
confident answer:

    1. Cultural DNA.  Does the artist's folder name contain any substring
       or surname hint listed in ``config/language_hints/<Language>.json``?
    2. Lyric NLP.     If a ``.txt`` sidecar exists, does langdetect
       classify it into one of the language's ``lang_codes``?
    3. iTunes genre.  Does the artist's primary iTunes genre contain any
       keyword from the language's ``keywords`` list?
    4. Review.        If nothing matches, move to
       ``UNIDENTIFIED_DIR/Audit_Needed/`` for manual review.

Hints file format
-----------------
Each JSON file under ``config/language_hints/`` describes one language.
Flat-list format (simplest, compatible with 03B)::

    [ "Arijit Singh", "Shreya Ghoshal", "Pritam" ]

Rich format (recommended, unlocks all four signals)::

    {
      "artists":   ["Arijit Singh", "Shreya Ghoshal"],
      "dna":       ["singh", "ghoshal", "khan", "kumar"],
      "keywords":  ["bollywood", "filmi", "ghazal", "bhangra"],
      "lang_codes": ["hi", "pa", "ur"]
    }

The file's basename (sans extension) becomes the language folder name —
so ``Hindi.json`` produces ``<SORTED_ROOT>/Hindi/``. Drop as many files
as you want; the script walks them in alphabetical order with no
hardcoded language priority.

Language-agnostic
-----------------
No Hindi, English, or Japanese strings are baked into this file. If you
have only one hint file (e.g. ``Japanese.json``), the script simply
partitions the library into "Japanese" and "Audit_Needed".
=============================================================================
"""

from __future__ import annotations

import logging

import json
import os
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from langdetect import DetectorFactory, detect

import config

DetectorFactory.seed = 0

HINTS_DIR = config._REPO_DIR / "config" / "language_hints"
REVIEW_ROOT = config.UNIDENTIFIED_DIR / "Audit_Needed"


# ---------------------------------------------------------------------------
# Hints loading
# ---------------------------------------------------------------------------
@dataclass
class LanguageProfile:
    """Typed view of one language hint file."""
    name: str
    artists: list[str] = field(default_factory=list)
    dna: set[str] = field(default_factory=set)
    keywords: set[str] = field(default_factory=set)
    lang_codes: set[str] = field(default_factory=set)


def _load_profiles() -> list[LanguageProfile]:
    profiles: list[LanguageProfile] = []
    if not HINTS_DIR.exists():
        return profiles

    for path in sorted(HINTS_DIR.glob("*.json")):
        if path.parent.name == "examples":
            continue
        lang = path.stem
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            print(f"[warn] bad hint file: {path}")
            continue

        prof = LanguageProfile(name=lang)
        if isinstance(raw, list):
            # Flat-list shortcut format: just artist substrings.
            prof.artists = [str(x).lower() for x in raw if x]
        elif isinstance(raw, dict):
            prof.artists = [str(x).lower() for x in raw.get("artists", [])]
            prof.dna = {str(x).lower() for x in raw.get("dna", [])}
            prof.keywords = {str(x).lower() for x in raw.get("keywords", [])}
            prof.lang_codes = {str(x).lower() for x in raw.get("lang_codes", [])}
        profiles.append(prof)
    return profiles


# ---------------------------------------------------------------------------
# Signal evaluators
# ---------------------------------------------------------------------------
def _match_dna(artist: str, profile: LanguageProfile) -> str | None:
    """Return a rationale if the artist name matches this language's DNA."""
    lower = artist.lower()
    # Whole-artist substring matches from the artists list.
    for needle in profile.artists:
        if needle and needle in lower:
            return f"artist:{needle}"
    # Token-level DNA markers (surnames, phonetic roots …).
    tokens = (
        lower.replace("&", " ")
        .replace(",", " ")
        .replace("-", " ")
        .replace(".", " ")
        .split()
    )
    for token in tokens:
        if token in profile.dna:
            return f"dna:{token}"
    # Keyword tokens embedded in the artist name (e.g. "bollywood").
    for kw in profile.keywords:
        if kw in lower:
            return f"kw:{kw}"
    return None


def _match_lyrics(lyric_file: Path, profile: LanguageProfile) -> str | None:
    if not lyric_file.exists() or not profile.lang_codes:
        return None
    try:
        text = lyric_file.read_text(encoding="utf-8", errors="ignore")[:500]
    except OSError:
        return None
    if len(text) < 20:
        return None
    try:
        code = detect(text)
    except Exception:  # noqa: BLE001
        return None
    if code.lower() in profile.lang_codes:
        return f"lyric:{code}"
    return None


_itunes_cache: dict[str, tuple[str, str]] = {}


def _itunes_lookup(artist: str) -> tuple[str, str]:
    """Cache-aware iTunes lookup. Returns ``(genre, country)``."""
    if artist in _itunes_cache:
        return _itunes_cache[artist]
    try:
        url = (
            "https://itunes.apple.com/search?"
            f"term={urllib.parse.quote(artist)}&entity=musicArtist&limit=1"
        )
        with urllib.request.urlopen(url, timeout=config.NETWORK_TIMEOUT_SECONDS) as resp:
            data = json.loads(resp.read().decode())
        if data.get("resultCount", 0) > 0:
            hit = data["results"][0]
            result = (
                hit.get("primaryGenreName", "unknown").lower(),
                hit.get("country", "unknown").upper(),
            )
            _itunes_cache[artist] = result
            return result
    except Exception:  # noqa: BLE001
        pass
    _itunes_cache[artist] = ("unknown", "unknown")
    return _itunes_cache[artist]


def _match_itunes(artist: str, profile: LanguageProfile) -> str | None:
    if not profile.keywords:
        return None
    genre, _country = _itunes_lookup(artist)
    for kw in profile.keywords:
        if kw in genre:
            return f"itunes:{genre}"
    return None


# ---------------------------------------------------------------------------
# Main routing loop
# ---------------------------------------------------------------------------
def titanium_resort() -> None:
    print("--- Phase 3D: DISABLED — language-based organisation has been removed. ---")
    print("    Use 04J_resort_enriched.py for tag-based sorting. No files changed.")
    return
    print("--- Phase 3D: Titanium multi-signal resort ---")
    config.require_music_root()
    config.ensure_dirs()

    profiles = _load_profiles()
    if not profiles:
        print(
            f"[info] no language hints in {HINTS_DIR} — nothing to do.\n"
            f"       Add a <Language>.json file (see README → Phase 3D)."
        )
        return

    print(f"Loaded {len(profiles)} language profile(s): "
          f"{[p.name for p in profiles]}")

    stats: dict[str, int] = {p.name: 0 for p in profiles}
    stats["review"] = 0

    REVIEW_ROOT.mkdir(parents=True, exist_ok=True)

    for root, dirs, files in os.walk(config.SORTED_ROOT):
        dirs[:] = [d for d in dirs if d not in config.SKIP_DIRNAMES]
        current_dir = Path(root)
        try:
            parts = current_dir.relative_to(config.SORTED_ROOT).parts
        except ValueError:
            continue
        if len(parts) < 2:
            continue  # Need at least <Language>/<Artist>/…

        artist_name = parts[1]

        for file in files:
            file_path = current_dir / file
            if file_path.suffix.lower() not in config.AUDIO_EXTENSIONS:
                continue

            lyric_file = file_path.with_suffix(".txt")

            # --- Evaluate the hierarchy of truth ----------------
            winner: LanguageProfile | None = None
            reason = ""

            # Tier 1: Cultural DNA
            for profile in profiles:
                hit = _match_dna(artist_name, profile)
                if hit:
                    winner, reason = profile, hit
                    break

            # Tier 2: Lyric NLP
            if not winner:
                for profile in profiles:
                    hit = _match_lyrics(lyric_file, profile)
                    if hit:
                        winner, reason = profile, hit
                        break

            # Tier 3: iTunes genre
            if not winner:
                for profile in profiles:
                    hit = _match_itunes(artist_name, profile)
                    if hit:
                        winner, reason = profile, hit
                        break

            # Tier 4: Review
            if not winner:
                target_dir = REVIEW_ROOT / artist_name
                stats["review"] += 1
                reason = "no signals"
            else:
                target_dir = config.SORTED_ROOT / winner.name / artist_name
                stats[winner.name] += 1

            target_dir.mkdir(parents=True, exist_ok=True)
            dest = target_dir / file
            if dest == file_path:
                continue
            if dest.exists():
                dest = dest.with_stem(f"{dest.stem}_dup")
            try:
                os.replace(file_path, dest)
                if lyric_file.exists():
                    os.replace(lyric_file, dest.with_suffix(".txt"))
                label = winner.name if winner else "REVIEW"
                print(f"  [{label}] {artist_name}/{file}  ({reason})")
            except Exception as exc:  # noqa: BLE001
                print(f"  [err] {file}: {exc}")

    # Prune empty directories under SORTED_ROOT.
    for root, _dirs, _files in os.walk(config.SORTED_ROOT, topdown=False):
        try:
            if not os.listdir(root):
                os.rmdir(root)
        except OSError as exc:
            logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)

    print("\n--- Done ---")
    for k, v in stats.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    titanium_resort()
