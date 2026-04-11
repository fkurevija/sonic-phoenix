"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 4: Enrichment
Script Name : polish_and_enrich.py
Status      : HISTORICAL EVOLUTION
Description : The master enrichment script integrating lyrics, art, and metadata.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 2: Identification & Enrichment (Internal Phase 15.3)
# Purpose: Master Library Polisher for metadata and assets.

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
from mutagen.mp3 import MP3

# Configuration
SORTED_ROOT = Path(r"t:\Music\Sorted")
DATA_DIR = SORTED_ROOT.parent / ".data"
PROGRESS_FILE = DATA_DIR / "enrichment_progress_v2.json"

# API Endpoints
ITUNES_URL = "https://itunes.apple.com/search"
LRCLIB_SEARCH_URL = "https://lrclib.net/api/search"

# JUNK REGEX (Strings to strip from titles/artists)
JUNK_PATTERNS = [
    r'www\..*?\.(pk|in|com|cc|net|org|pk)', # URLs
    r'songslover', r'pagalworld', r'djmaza', r'mp3mad', r'hungamatime', # Sites
    r'\[.*?\]', r'\(.*?\)', # Brackets (often contain junk)
    r'128kbps', r'320kbps', r'vbr', r'hq', # Quality
    r'official video', r'full song', r'remix by.*', # Metadata noise
]

def denoise(text):
    """Strip all known junk from a string."""
    if not text: return ""
    clean = text
    # Strip leading track numbers (e.g., 01. , 1-04 - )
    clean = re.sub(r'^(\d+[-.])+\s*', '', clean)
    for pattern in JUNK_PATTERNS:
        clean = re.sub(pattern, '', clean, flags=re.IGNORECASE)
    return clean.strip()

def get_fuzzy_ratio(s1, s2):
    """Calculate the similarity ratio between two strings."""
    return difflib.SequenceMatcher(None, s1.lower(), s2.lower()).ratio()

def get_tags_v4(file_path):
    """Extract and denoise artist and title for search query."""
    artist, title = None, None
    try:
        if file_path.suffix.lower() == '.mp3':
            audio = EasyID3(file_path)
            artist = audio.get('artist', [None])[0]
            title = audio.get('title', [None])[0]
    except: pass

    # If Tag Artist is messy or Unknown, try Filename Parsing
    if not artist or artist.lower() in ("unknown", "various artists", "va"):
        filename = file_path.stem
        if ' - ' in filename:
            parts = filename.split(' - ')
            artist = parts[0]
            title = ' '.join(parts[1:])
        else:
            artist = file_path.parent.name
            title = filename

    return denoise(artist), denoise(title)

def fetch_official_metadata(artist, title):
    """Fetch official metadata and art from iTunes with fallbacks."""
    search_queries = [
        f"{artist} {title}",
        f"{title}", # Title only fallback
        f"{artist.split(',')[0]} {title}", # Try first artist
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
                    res_album = result.get('collectionName', '')
                    
                    # Verify Match (Fuzzy)
                    if get_fuzzy_ratio(title, res_title) > 0.7:
                        art_url = result.get('artworkUrl100', '').replace('100x100', '1000x1000')
                        return {
                            "artist": res_artist,
                            "title": res_title,
                            "album": res_album,
                            "art_url": art_url
                        }
            time.sleep(0.3)
        except: pass
    return None

def update_tags(file_path, meta):
    """Update file with official metadata (MP3 and FLAC)."""
    try:
        if file_path.suffix.lower() == '.mp3':
            audio = EasyID3(file_path)
            audio['artist'] = meta['artist']
            audio['title'] = meta['title']
            audio['album'] = meta['album']
            audio.save()
            return True
        elif file_path.suffix.lower() == '.flac':
            audio = FLAC(file_path)
            audio['artist'] = meta['artist']
            audio['title'] = meta['title']
            audio['album'] = meta['album']
            audio.save()
            return True
    except Exception as e:
        print(f"  [TAG ERROR] {e}")
    return False

def rename_file(file_path, official_title):
    """Rename file to Official Title.mp3 (safe version)."""
    try:
        clean_title = "".join([c for c in official_title if c.isalnum() or c in (' ', '-', '_')]).strip()
        new_path = file_path.parent / f"{clean_title}{file_path.suffix}"
        
        if file_path == new_path: return file_path
        
        # Handle duplicates
        counter = 1
        while new_path.exists():
            new_path = file_path.parent / f"{clean_title} ({counter}){file_path.suffix}"
            counter += 1
            
        os.rename(file_path, new_path)
        return new_path
    except: return file_path

def fetch_lyrics_v3(artist, title):
    """Fetch clean lyrics from LRCLib."""
    try:
        params = urllib.parse.urlencode({"q": f"{artist} {title}"})
        url = f"{LRCLIB_SEARCH_URL}?{params}"
        req = urllib.request.Request(url, headers={'User-Agent': 'PolisherV3/1.0'})
        with urllib.request.urlopen(req) as response:
            results = json.loads(response.read().decode())
            for res in results:
                if get_fuzzy_ratio(title, res.get('trackName', '')) > 0.7:
                    return res.get('plainLyrics', res.get('syncedLyrics', None))
    except: pass
    return None

def polish_and_enrich():
    print("--- Phase 15.3: Master Library Polisher Started ---")
    
    # Load Progress
    progress = {}
    if PROGRESS_FILE.exists():
        with open(PROGRESS_FILE, 'r') as f:
            progress = json.load(f)
    
    stats = {"denoised": 0, "art": 0, "lyrics": 0, "renamed": 0}
    
    # Collect All Files
    files_to_process = []
    for lang_dir in [SORTED_ROOT / "English", SORTED_ROOT / "Hindi"]:
        if not lang_dir.exists(): continue
        for root, dirs, files in os.walk(lang_dir):
            for f in files:
                if f.lower().endswith(('.mp3', '.flac')):
                    files_to_process.append(Path(root) / f)

    total = len(files_to_process)
    print(f"Total Tracks to Polish: {total}\n")

    for idx, file_path in enumerate(files_to_process):
        # file_id mapping becomes unstable if we rename, so we process one-by-one
        
        # 1. Denoise and Search
        orig_artist, orig_title = get_tags_v4(file_path)
        print(f"[{idx}/{total}] Processing: {orig_artist} - {orig_title}")

        meta = fetch_official_metadata(orig_artist, orig_title)
        current_file = file_path
        
        if meta:
            # 2. Update Tags to Official Metadata
            if update_tags(current_file, meta):
                print(f"  [METADATA] Officially Synced: {meta['title']}")
                stats["denoised"] += 1
            
            # 3. Rename File to Official Title
            new_file = rename_file(current_file, meta['title'])
            if new_file != current_file:
                print(f"  [RENAME] {current_file.name} -> {new_file.name}")
                current_file = new_file
                stats["renamed"] += 1
            
            # 4. Fetch 1000x1000 Art
            art_path = current_file.with_suffix('.jpg')
            if not art_path.exists():
                try:
                    urllib.request.urlretrieve(meta['art_url'], art_path)
                    print(f"  [ART] Success (1000x1000)")
                    stats["art"] += 1
                except: pass
            
            # 5. Fetch Lyrics
            lyr_path = current_file.with_suffix('.txt')
            if not lyr_path.exists():
                lyrics = fetch_lyrics_v3(meta['artist'], meta['title'])
                if lyrics:
                    try:
                        with open(lyr_path, 'w', encoding='utf-8') as f:
                            f.write(lyrics)
                        print(f"  [LYRICS] Success")
                        stats["lyrics"] += 1
                    except: pass

        # Short pause for rate-limit
        time.sleep(0.4)

    print(f"\n--- Master Polishing Complete ---")
    print(f"Tracks Officially Synced: {stats['denoised']}")
    print(f"Files Renamed:           {stats['renamed']}")
    print(f"Artwork Fetched:          {stats['art']}")
    print(f"Lyrics Fetched:           {stats['lyrics']}")

if __name__ == "__main__":
    polish_and_enrich()
