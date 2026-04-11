"""
=============================================================================
Sonic Phoenix — Phase 4H: Polish + enrich (v5, HISTORICAL)
=============================================================================
Status : HISTORICAL — fifth-iteration master polisher. The "strict
         subset match" function in here is the direct ancestor of the
         matcher used in 04I (the canonical script). Keep this file as
         the cleanest reference implementation of the matcher logic.
Run if : You want a single-threaded, easy-to-debug version of the
         polisher. For real bulk runs, use 04I.

Improvements over 04G
---------------------
- ``denoise()`` regex catches more cdrip/torrent-site domains
  (jaynyctorrents, mp3zica, mr-jatt, wapking, freshmaza, etc.)
- ``clean_alpha()`` strips everything except a-z0-9 so substring
  matches survive collaboration suffixes
  ("Eminem" vs "Eminem, RBX & Sticky Fingaz")
- ``is_match()`` requires *both* artist and title to match (substring or
  >0.75 fuzzy ratio), with one carve-out for the inverted case where
  the filename swapped artist and title
- Detects "Unknown / Various / NoArtist / Soundtrack" placeholders and
  forces a filename re-parse
- Walks every language folder under SORTED_ROOT (the original was
  hardcoded to English/Hindi)
=============================================================================
"""

from __future__ import annotations

import difflib
import json
import os
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

from mutagen.easyid3 import EasyID3

import config

ITUNES_URL = "https://itunes.apple.com/search"
LRCLIB_SEARCH_URL = "https://lrclib.net/api/search"

JUNK_PATTERNS = [
    r"(www\.)?[a-zA-Z0-9-]+\.(com|net|org|pk|in|me|biz|info|co|uk|cc|us)(\.[a-zA-Z]{2})?",
    r"jaynyctorrents", r"mp3zica", r"mr-jatt", r"wapking", r"freshmaza",
    r"songslover", r"pagalworld", r"djmaza", r"mp3mad", r"hungamatime",
    r"\[.*?\]", r"\(.*?\)",
    r"128kbps", r"320kbps", r"vbr", r"hq", r"cdrip",
    r"official video", r"full song", r"remix by.*", r"dj .* remix",
    r"kbps", r"original clean", r"exclusive",
]

PLACEHOLDER_TOKENS = ("unknown", "noartist", "various", "soundtrack")


def denoise(text: str | None) -> str:
    if not text:
        return ""
    clean = re.sub(r"^(\d+[-.])+\s*", "", text)
    for pattern in JUNK_PATTERNS:
        clean = re.sub(pattern, "", clean, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", clean).strip(" -_")


def clean_alpha(s: str) -> str:
    """Strip everything but ``[a-z0-9]`` for bulletproof substring matching."""
    return re.sub(r"[^a-z0-9]", "", s.lower())


def get_fuzzy_ratio(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio()


def is_match(q_art: str, q_tit: str, r_art: str, r_tit: str) -> bool:
    """v6 strict subset matcher: artist AND title must agree."""
    c_qa, c_qt = clean_alpha(q_art), clean_alpha(q_tit)
    c_ra, c_rt = clean_alpha(r_art), clean_alpha(r_tit)

    if len(c_qa) < 2 and len(c_qt) < 2:
        return False

    art_match = False
    if len(c_qa) > 2 and (c_qa in c_ra or c_ra in c_qa):
        art_match = True
    elif len(c_qa) > 2 and get_fuzzy_ratio(c_qa, c_ra) > 0.75:
        art_match = True

    tit_match = False
    if len(c_qt) > 2 and (c_qt in c_rt or c_rt in c_qt):
        tit_match = True
    elif len(c_qt) > 2 and get_fuzzy_ratio(c_qt, c_rt) > 0.75:
        tit_match = True

    # Inverted case: filename had artist and title swapped.
    inverted = len(c_qa) > 2 and (c_qa in c_rt or c_rt in c_qa)
    return (art_match and tit_match) or inverted


def get_tags_v6(file_path: Path) -> tuple[str, str]:
    artist: str | None = None
    title: str | None = None
    try:
        if file_path.suffix.lower() == ".mp3":
            audio = EasyID3(file_path)
            artist = (audio.get("artist") or [None])[0]
            title = (audio.get("title") or [None])[0]
    except Exception:  # noqa: BLE001
        pass

    if artist and any(tok in clean_alpha(artist) for tok in PLACEHOLDER_TOKENS):
        artist = None

    filename = file_path.stem
    if not artist:
        if " - " in filename:
            parts = filename.split(" - ")
            artist, title = parts[0], " ".join(parts[1:])
        else:
            artist, title = file_path.parent.name, filename

    if artist and any(tok in clean_alpha(artist) for tok in PLACEHOLDER_TOKENS):
        artist = ""

    return denoise(artist), denoise(title or "")


def fetch_official_v6(artist: str, title: str) -> dict | None:
    queries = [f"{artist} {title}".strip()]
    if title:
        queries.append(title)
    if artist and "," in artist:
        queries.append(f"{artist.split(',')[0]} {title}".strip())

    for query in queries:
        if not query:
            continue
        try:
            params = urllib.parse.urlencode(
                {"term": query, "entity": "musicTrack", "limit": 10}
            )
            with urllib.request.urlopen(
                f"{ITUNES_URL}?{params}", timeout=config.NETWORK_TIMEOUT_SECONDS
            ) as response:
                data = json.loads(response.read().decode())
            for res in data.get("results", []):
                if is_match(
                    artist, title, res.get("artistName", ""), res.get("trackName", "")
                ):
                    return {
                        "artist": res.get("artistName", ""),
                        "title": res.get("trackName", ""),
                        "album": res.get("collectionName", "Unknown"),
                        "art_url": res.get("artworkUrl100", "").replace(
                            "100x100", "1000x1000"
                        ),
                    }
            time.sleep(0.3)
        except Exception:  # noqa: BLE001
            pass
    return None


def polish_v5() -> None:
    print("--- Phase 4H: Polish + enrich v5 ---")
    config.require_music_root()

    if not config.SORTED_ROOT.exists():
        print(f"[error] {config.SORTED_ROOT} does not exist.")
        return

    files: list[Path] = []
    for root, dirs, fnames in os.walk(config.SORTED_ROOT):
        dirs[:] = [d for d in dirs if d not in config.SKIP_DIRNAMES]
        for f in fnames:
            if f.lower().endswith((".mp3", ".flac")):
                files.append(Path(root) / f)

    total = len(files)
    stats = {"synced": 0, "skipped": 0}

    for idx, file_path in enumerate(files):
        artist, title = get_tags_v6(file_path)

        art_path = file_path.with_suffix(".jpg")
        lyr_path = file_path.with_suffix(".txt")

        path_str = clean_alpha(str(file_path))
        is_clean_path = not any(
            x in path_str for x in ["unknown", "noartist", "songslover", "pagalworld"]
        )

        if art_path.exists() and lyr_path.exists() and is_clean_path:
            stats["skipped"] += 1
            if idx % 100 == 0:
                print(f"[{idx}/{total}] skip (clean): {title}")
            continue

        print(f"[{idx}/{total}] '{artist}' - '{title}'")

        meta = fetch_official_v6(artist, title)
        if meta:
            try:
                if file_path.suffix.lower() == ".mp3":
                    audio = EasyID3(file_path)
                    audio["artist"] = meta["artist"]
                    audio["title"] = meta["title"]
                    audio["album"] = meta["album"]
                    audio.save()

                if not art_path.exists() and meta.get("art_url"):
                    urllib.request.urlretrieve(meta["art_url"], art_path)

                clean_t = "".join(
                    c for c in meta["title"] if c.isalnum() or c in (" ", "-", "_")
                ).strip()
                if clean_t:
                    new_path = file_path.parent / f"{clean_t}{file_path.suffix}"
                    if new_path != file_path and not new_path.exists():
                        os.rename(file_path, new_path)
                        file_path = new_path

                print(f"  [OK] {meta['title']}")
                stats["synced"] += 1
            except OSError as exc:
                print(f"  [warn] {exc}")
        else:
            print("  [skip] no confident match")

        time.sleep(0.3)

    print("\n--- v5 polish complete ---")
    print(f"  synced  : {stats['synced']}")
    print(f"  skipped : {stats['skipped']}")


if __name__ == "__main__":
    polish_v5()
