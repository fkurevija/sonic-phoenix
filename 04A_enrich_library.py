"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 4: Enrichment
Script Name : enrich_library.py
Status      : HISTORICAL EVOLUTION
Description : Initial conceptual script for fetching lyrics and high-res art over APIs.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 2: Identification & Enrichment (Internal Phase 15.1)
# Purpose: Master Enrichment Engine for broad library enrichment.

import os
import json
import time
import urllib.request
import urllib.parse
from pathlib import Path
from mutagen.mp3 import MP3
from mutagen.flac import FLAC
from mutagen.easyid3 import EasyID3

# Configuration
SORTED_ROOT = Path(r"t:\Music\Sorted")
DATA_DIR = SORTED_ROOT.parent / ".data"
PROGRESS_FILE = DATA_DIR / "enrichment_progress.json"

# API Endpoints
ITUNES_URL = "https://itunes.apple.com/search"
LRCLIB_URL = "https://lrclib.net/api/get"

def get_tags(file_path):
    """Extract artist and title from tags or filename."""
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

    # Fallback to Path: /Artist/Title.mp3
    if not artist: artist = file_path.parent.name
    if not title: title = file_path.stem
    
    # Clean Title (Remove common clutter)
    title = title.split(' (')[0].split(' - ')[0].strip()
    return artist, title

def fetch_art(artist, title):
    """Fetch 1000x1000 artwork from iTunes."""
    try:
        query = f"{artist} {title}"
        params = urllib.parse.urlencode({"term": query, "entity": "musicTrack", "limit": 1})
        url = f"{ITUNES_URL}?{params}"
        with urllib.request.urlopen(url) as response:
            data = json.loads(response.read().decode())
            if data['resultCount'] > 0:
                art_url = data['results'][0].get('artworkUrl100', '')
                if art_url:
                    # Force High Res
                    return art_url.replace('100x100', '1000x1000')
    except: pass
    return None

def fetch_lyrics(artist, title):
    """Fetch clean lyrics from LRCLib."""
    try:
        params = urllib.parse.urlencode({"artist": artist, "track": title})
        url = f"{LRCLIB_URL}?{params}"
        with urllib.request.urlopen(url) as response:
            data = json.loads(response.read().decode())
            return data.get('plainLyrics', data.get('syncedLyrics', None))
    except: pass
    return None

def enrich_library():
    print("--- Phase 15.1: Master Enrichment Engine Started ---")
    
    # Load Progress
    progress = {}
    if PROGRESS_FILE.exists():
        with open(PROGRESS_FILE, 'r') as f:
            progress = json.load(f)
    
    stats = {"art_success": 0, "lyrics_success": 0, "skipped": 0}
    
    # Collect Files
    files_to_process = []
    for root, dirs, files in os.walk(SORTED_ROOT):
        for f in files:
            if f.lower().endswith(('.mp3', '.flac')):
                files_to_process.append(Path(root) / f)

    total = len(files_to_process)
    print(f"Found {total} tracks. Starting enrichment...\n")

    for idx, file_path in enumerate(files_to_process):
        file_id = str(file_path.relative_to(SORTED_ROOT))
        
        # Check if already processed
        current_state = progress.get(file_id, {"art": False, "lyrics": False})
        art_path = file_path.with_suffix('.jpg')
        lyr_path = file_path.with_suffix('.txt')
        
        if art_path.exists(): current_state["art"] = True
        if lyr_path.exists(): current_state["lyrics"] = True

        if current_state["art"] and current_state["lyrics"]:
            stats["skipped"] += 1
            if idx % 100 == 0: print(f"[{idx}/{total}] Skipping already enriched: {file_path.name}")
            continue

        artist, title = get_tags(file_path)
        print(f"[{idx}/{total}] Processing: {artist} - {title}")

        # 1. Fetch Art
        if not current_state["art"]:
            art_url = fetch_art(artist, title)
            if art_url:
                try:
                    urllib.request.urlretrieve(art_url, art_path)
                    current_state["art"] = True
                    stats["art_success"] += 1
                    print(f"  [ART] Success")
                except: print(f"  [ART] Failed to save")
        
        # 2. Fetch Lyrics
        if not current_state["lyrics"]:
            lyrics_text = fetch_lyrics(artist, title)
            if lyrics_text:
                try:
                    with open(lyr_path, 'w', encoding='utf-8') as f:
                        f.write(lyrics_text)
                    current_state["lyrics"] = True
                    stats["lyrics_success"] += 1
                    print(f"  [LYRICS] Success")
                except: print(f"  [LYRICS] Failed to save")

        # Save State
        progress[file_id] = current_state
        if idx % 10 == 0:
            with open(PROGRESS_FILE, 'w') as f:
                json.dump(progress, f, indent=4)
        
        # Self-Limit
        time.sleep(0.3)

    # Final Progress Save
    with open(PROGRESS_FILE, 'w') as f:
        json.dump(progress, f, indent=4)

    print(f"\n--- Enrichment Phase Complete ---")
    print(f"Artwork Fetched: {stats['art_success']}")
    print(f"Lyrics Fetched:  {stats['lyrics_success']}")
    print(f"Already Clean:   {stats['skipped']}")

if __name__ == "__main__":
    enrich_library()
