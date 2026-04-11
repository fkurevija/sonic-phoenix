"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 4: Enrichment
Script Name : art_decorator.py
Status      : HISTORICAL EVOLUTION
Description : Standalone module handling Mutagen ID3 manipulation and image embedding.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 2: Identification & Enrichment (Internal Phase 6)
# Purpose: Art Decorator: Migrates local art and fetches missing covers.
#
# TECHNIQUES APPLIED:
# 1. Local Art Migration: Scans original parent directories for existing image files 
#    (jpg, png, etc.) and migrates them to the new Sorted structure before attempting 
#    any internet downloads, preserving original collector's assets.
# 2. High-Resolution Cover Fetch: Uses the iTunes Search API to locate official 
#    album art for identified tracks. Includes a "Resolution Upgrade" step that 
#    automatically modifies the 100x100 thumbnail URL to fetch 600x600 high-quality 
#    covers.
# 3. Atomic Directory Cleanup: Includes a recursive directory pruning step that deletes 
#    discarded parent folders once all music and art assets have been successfully 
#    extracted.

import os
import json
import shutil
import urllib.request
import urllib.parse
from pathlib import Path
from langdetect import detect, DetectorFactory

# Consistent language detection
DetectorFactory.seed = 0

# Configuration
MUSIC_ROOT = Path(r"t:\Music")
DATA_DIR = MUSIC_ROOT / ".data"
Sonic Phoenix_DIR = MUSIC_ROOT / "sonic-phoenix"
CATALOG_FILE = DATA_DIR / "catalog.json"
RESULTS_FILE = DATA_DIR / "shazam_hash_results.json"
SORTED_ROOT = MUSIC_ROOT / "Sorted"

IMAGE_EXTS = {'.jpg', '.jpeg', '.png', '.bmp', '.gif', '.tif', '.tiff'}
LANG_MAP = {
    'hi': 'Hindi', 'pa': 'Punjabi', 'en': 'English', 'te': 'Telugu', 'ta': 'Tamil',
    'es': 'Spanish', 'fr': 'French', 'de': 'German', 'it': 'Italian', 'nl': 'Dutch',
    'pt': 'Portuguese', 'ru': 'Russian', 'ja': 'Japanese', 'ko': 'Korean',
    'id': 'Indonesian', 'tr': 'Turkish', 'ar': 'Arabic',
}

def detect_lang(text):
    try:
        code = detect(text)
        return LANG_MAP.get(code, code.upper())
    except:
        return "Unknown"

def sanitize_name(name, max_length=100):
    if not name: return "Unknown"
    for char in '<>:"/\\|?*':
        name = name.replace(char, "_")
    return name.strip()[:max_length].strip().rstrip('.')

def fetch_itunes_art(artist, album):
    """Search iTunes for high-quality cover art."""
    try:
        query = f"{artist} {album}"
        url = f"https://itunes.apple.com/search?term={urllib.parse.quote(query)}&entity=album&limit=1"
        with urllib.request.urlopen(url) as response:
            data = json.loads(response.read().decode())
            if data['resultCount'] > 0:
                # Get the 100x100 URL and upgrade to 600x600 for better quality
                art_url = data['results'][0]['artworkUrl100'].replace("100x100bb", "600x600bb")
                return art_url
    except:
        pass
    return None

def migrate_and_fetch():
    print("--- Phase 6: Art Decorator Started ---")
    
    if not CATALOG_FILE.exists() or not RESULTS_FILE.exists():
        print("Error: Required state files missing.")
        return

    with open(CATALOG_FILE, 'r', encoding='utf-8') as f:
        catalog = json.load(f)
    with open(RESULTS_FILE, 'r', encoding='utf-8') as f:
        shazam_results = json.load(f)
    
    hashes = catalog.get("hashes", {})
    stats = {"local_moved": 0, "fetched": 0, "skipped": 0}
    processed_folders = set()

    print("\n[Step 1/2] Migrating Local Art...")
    for h, paths in hashes.items():
        if not paths: continue
        
        result = shazam_results.get(h, {})
        is_id = result.get("success", False)
        
        # 1. Determine the Destination Folder
        if is_id:
            artist = sanitize_name(result.get("artist", "Unknown"), 40)
            title = sanitize_name(result.get("title", ""), 60)
            album = sanitize_name(result.get("album", "Unknown Album"), 40)
            lang = detect_lang(f"{artist} {title}")
            dest_dir = SORTED_ROOT / lang / artist / album
        else:
            primary_path = Path(paths[0])
            lang = detect_lang(primary_path.stem)
            try:
                rel_path = primary_path.relative_to(MUSIC_ROOT)
                dest_dir = SORTED_ROOT / "Unidentified" / lang / rel_path.parent
            except:
                dest_dir = SORTED_ROOT / "Unidentified" / lang
        
        if not dest_dir.exists(): continue
        
        # 2. Scan Old Parent For Art
        old_parent = Path(paths[0]).parent
        if old_parent.exists() and old_parent not in processed_folders:
            for item in old_parent.iterdir():
                if item.suffix.lower() in IMAGE_EXTS:
                    target_art = dest_dir / item.name
                    if not target_art.exists():
                        try:
                            shutil.copy2(item, target_art)
                            stats["local_moved"] += 1
                            print(f"[LOCAL] {item.name} -> {dest_dir.name}")
                        except: pass
            processed_folders.add(old_parent)

        # 3. Internet Fetch for Identified Albums
        if is_id and not any(f.suffix.lower() in IMAGE_EXTS for f in dest_dir.iterdir()):
            # If no art exists yet, try iTunes
            artist = result.get("artist")
            album = result.get("album")
            if artist and album and (dest_dir not in processed_folders): # Reuse set for fetching too
                print(f"[SEARCH] Fetching art for {artist} - {album}...")
                art_url = fetch_itunes_art(artist, album)
                if art_url:
                    try:
                        dest_art = dest_dir / "cover.jpg"
                        urllib.request.urlretrieve(art_url, dest_art)
                        stats["fetched"] += 1
                        print(f"[FETCH] Saved high-res art to {dest_dir.name}")
                    except: pass
                processed_folders.add(dest_dir) # Mark as checked

    print("\n[Step 2/2] Final Clean Sweep...")
    cleanup_dirs(MUSIC_ROOT)
    
    print(f"\n--- Art Mission Accomplished ---")
    print(f"Local Images Migrated: {stats['local_moved']}")
    print(f"Internet Covers Fetched: {stats['fetched']}")
    print("Empty folders pruned.")

def cleanup_dirs(root_path):
    skip_dirs = {"sonic-phoenix", "Sorted", ".agents", ".venv", "Duplicates_Staging", "ffmpeg"}
    for root, dirs, files in os.walk(root_path, topdown=False):
        current_dir = Path(root)
        if any(skip in current_dir.parts for skip in skip_dirs):
            continue
        if not os.listdir(root):
            try:
                os.rmdir(root)
                print(f"[CLEANUP] Deleted empty folder: {root}")
            except: pass

if __name__ == "__main__":
    migrate_and_fetch()
