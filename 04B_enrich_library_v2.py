"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 4: Enrichment
Script Name : enrich_library_v2.py
Status      : HISTORICAL EVOLUTION
Description : Intermediate iteration adding API error handling.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 2: Identification & Enrichment (Internal Phase 15.2)
# Purpose: High-Precision Enrichment Engine using advanced cleanup.

import os
import json
import time
import urllib.request
import urllib.parse
import difflib
import re
from pathlib import Path
from mutagen.easyid3 import EasyID3
from mutagen.flac import FLAC

# Configuration
SORTED_ROOT = Path(r"t:\Music\Sorted")
DATA_DIR = SORTED_ROOT.parent / ".data"
PROGRESS_FILE = DATA_DIR / "enrichment_progress_v2.json"

# API Endpoints
ITUNES_URL = "https://itunes.apple.com/search"
LRCLIB_SEARCH_URL = "https://lrclib.net/api/search"

def clean_artist(artist):
    """Get the primary artist ONLY for better search luck."""
    # Split on common delimiters
    primary = re.split(r'[&,;]|feat\.|ft\.|vs\.', artist, flags=re.IGNORECASE)[0]
    return primary.strip()

def clean_title(title):
    """Clean title while keeping essentials."""
    # Remove junk
    title = re.sub(r'\[.*?\]|\(.*?\)', '', title) # Remove [] and ()
    return title.strip()

def get_fuzzy_ratio(s1, s2):
    """Calculate the similarity ratio between two strings."""
    return difflib.SequenceMatcher(None, s1.lower(), s2.lower()).ratio()

def get_tags_v2(file_path):
    """Extract and clean artist and title."""
    artist, title = None, None
    try:
        if file_path.suffix.lower() == '.mp3':
            audio = EasyID3(file_path)
            artist = audio.get('artist', [None])[0]
            title = audio.get('title', [None])[0]
        elif file_path.suffix.lower() == '.flac':
            audio = FLAC(file_path)
            artist = audio.get('artist', [None])[0]
            title = audio.get('title', [None])[0]
    except: pass

    if not artist: artist = file_path.parent.name
    if not title: title = file_path.stem
    
    return artist, title

def fetch_art_v2(artist, title):
    """Fetch 1000x1000 artwork with fuzzy verification."""
    search_queries = [
        f"{artist} {title}",
        f"{clean_artist(artist)} {title}",
        f"{clean_artist(artist)} {clean_title(title)}"
    ]
    
    for query in search_queries:
        try:
            params = urllib.parse.urlencode({"term": query, "entity": "musicTrack", "limit": 5})
            url = f"{ITUNES_URL}?{params}"
            with urllib.request.urlopen(url) as response:
                data = json.loads(response.read().decode())
                for result in data.get('results', []):
                    res_artist = result.get('artistName', '')
                    res_title = result.get('trackName', '')
                    
                    # Fuzzy Verify
                    if get_fuzzy_ratio(artist, res_artist) > 0.6 or get_fuzzy_ratio(title, res_title) > 0.6:
                        art_url = result.get('artworkUrl100', '')
                        if art_url:
                            return art_url.replace('100x100', '1000x1000')
            time.sleep(0.5)
        except: pass
    return None

def fetch_lyrics_v2(artist, title):
    """Fetch lyrics from LRCLib using search API and fuzzy verification."""
    search_queries = [
        f"{artist} {title}",
        f"{clean_artist(artist)} {title}",
        f"{clean_artist(artist)} {clean_title(title)}"
    ]

    for query in search_queries:
        try:
            params = urllib.parse.urlencode({"q": query})
            url = f"{LRCLIB_SEARCH_URL}?{params}"
            req = urllib.request.Request(url, headers={'User-Agent': 'EnricherV2/1.0'})
            with urllib.request.urlopen(req) as response:
                results = json.loads(response.read().decode())
                for res in results:
                    res_artist = res.get('artistName', '')
                    res_title = res.get('trackName', '')
                    
                    if get_fuzzy_ratio(artist, res_artist) > 0.6 or get_fuzzy_ratio(title, res_title) > 0.6:
                        return res.get('plainLyrics', res.get('syncedLyrics', None))
            time.sleep(0.5)
        except: pass
    return None

def enrich_library_v2():
    print("--- Phase 15.2: High-Precision Enrichment Engine Started ---")
    
    # Load Progress
    progress = {}
    if PROGRESS_FILE.exists():
        with open(PROGRESS_FILE, 'r') as f:
            progress = json.load(f)
    
    stats = {"art_success": 0, "lyrics_success": 0, "skipped": 0, "failed": 0}
    
    # Collect All Files in English and Hindi
    files_to_process = []
    for lang_dir in [SORTED_ROOT / "English", SORTED_ROOT / "Hindi"]:
        if not lang_dir.exists(): continue
        for root, dirs, files in os.walk(lang_dir):
            for f in files:
                if f.lower().endswith(('.mp3', '.flac')):
                    files_to_process.append(Path(root) / f)

    total = len(files_to_process)
    print(f"Found {total} tracks total (English & Hindi). Filtering...\n")

    for idx, file_path in enumerate(files_to_process):
        file_id = str(file_path.relative_to(SORTED_ROOT))
        
        art_path = file_path.with_suffix('.jpg')
        lyr_path = file_path.with_suffix('.txt')
        
        # Check if already has both
        if art_path.exists() and lyr_path.exists():
            stats["skipped"] += 1
            if idx % 100 == 0: print(f"[{idx}/{total}] Skipping (Complete): {file_path.name}")
            continue

        artist, title = get_tags_v2(file_path)
        print(f"[{idx}/{total}] Enriching: {artist} - {title}")

        # 1. Fetch Art (Only if missing)
        if not art_path.exists():
            art_url = fetch_art_v2(artist, title)
            if art_url:
                try:
                    urllib.request.urlretrieve(art_url, art_path)
                    stats["art_success"] += 1
                    print(f"  [ART] Success (1000x1000)")
                except: print(f"  [ART] Download failed")
        
        # 2. Fetch Lyrics (Only if missing)
        if not lyr_path.exists():
            lyrics_text = fetch_lyrics_v2(artist, title)
            if lyrics_text:
                try:
                    with open(lyr_path, 'w', encoding='utf-8') as f:
                        f.write(lyrics_text)
                    stats["lyrics_success"] += 1
                    print(f"  [LYRICS] Success")
                except: print(f"  [LYRICS] Write failed")

        # Save Progress State
        if idx % 20 == 0:
            with open(PROGRESS_FILE, 'w') as f:
                json.dump({"last_idx": idx, "stats": stats}, f)

    print(f"\n--- High-Precision Enrichment Complete ---")
    print(f"Art Fetched:    {stats['art_success']}")
    print(f"Lyrics Fetched: {stats['lyrics_success']}")
    print(f"Already Clean:  {stats['skipped']}")

if __name__ == "__main__":
    enrich_library_v2()
