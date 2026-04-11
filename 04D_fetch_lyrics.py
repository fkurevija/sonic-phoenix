"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 4: Enrichment
Script Name : fetch_lyrics.py
Status      : HISTORICAL EVOLUTION
Description : Standalone lyrics API wrapper.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 2: Identification & Enrichment
# Purpose: Fetches lyrics for sorted tracks from the Lyrics.ovh API.

import os
import json
import urllib.request
import urllib.parse
import time
from pathlib import Path
from mutagen.mp3 import MP3
from mutagen.flac import FLAC
from mutagen.easymp4 import EasyMP4

# Configuration
SORTED_ROOT = Path(r"t:\Music\Sorted")

def get_metadata(file_path):
    """Extract Artist and Title from ID3 tags."""
    try:
        ext = file_path.suffix.lower()
        if ext == '.mp3':
            audio = MP3(file_path)
            return audio.get('TPE1', [''])[0], audio.get('TIT2', [''])[0]
        elif ext == '.flac':
            audio = FLAC(file_path)
            return audio.get('artist', [''])[0], audio.get('title', [''])[0]
        elif ext == '.m4a':
            audio = EasyMP4(file_path)
            return audio.get('artist', [''])[0], audio.get('title', [''])[0]
    except:
        pass
    return None, None

def fetch_lyrics(artist, title):
    """Fetch lyrics from Lyrics.ovh."""
    try:
        url = f"https://api.lyrics.ovh/v1/{urllib.parse.quote(artist)}/{urllib.parse.quote(title)}"
        with urllib.request.urlopen(url) as response:
            data = json.loads(response.read().decode())
            return data.get('lyrics')
    except:
        return None

def run_lyricist():
    print("--- Phase 12: The Lyricist Started ---")
    
    stats = {"success": 0, "failed": 0, "skipped": 0}
    
    # Walk through Sorted
    for root, dirs, files in os.walk(SORTED_ROOT):
        for file in files:
            file_path = Path(root) / file
            if file_path.suffix.lower() not in {'.mp3', '.flac', '.m4a'}:
                continue
                
            # Check if lyrics already exist
            lyric_file = file_path.with_suffix('.txt')
            if lyric_file.exists():
                stats["skipped"] += 1
                continue
            
            artist, title = get_metadata(file_path)
            if not artist or not title:
                # Fallback to filename if tags are empty
                title = file_path.stem
                artist = file_path.parent.parent.name # Assumes Lang/Artist/Album structure
            
            if artist and title:
                print(f"[SEARCH] {artist} - {title}...")
                lyrics = fetch_lyrics(artist, title)
                if lyrics:
                    try:
                        with open(lyric_file, 'w', encoding='utf-8') as f:
                            f.write(lyrics)
                        stats["success"] += 1
                        print(f"  [FOUND] Saved to {lyric_file.name}")
                    except Exception as e:
                        print(f"  [ERROR] {e}")
                else:
                    stats["failed"] += 1
                    # We'll create a tiny empty mark to avoid re-searching failed ones? 
                    # No, let's leave them for now.
                    print(f"  [NOT FOUND]")
                
                # Rate limit safety
                time.sleep(1)

    print(f"\n--- Lyricist Sweep Complete ---")
    print(f"Lyrics Found:  {stats['success']}")
    print(f"Not Found:     {stats['failed']}")
    print(f"Already Had:   {stats['skipped']}")

if __name__ == "__main__":
    run_lyricist()
