"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 4: Enrichment
Script Name : deep_art_sync.py
Status      : HISTORICAL EVOLUTION
Description : Targeted forced-sync to grab 1000x1000px artwork covering API failures.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 2: Identification & Enrichment
# Purpose: Final Deep Art Sync and HD cover fetch.

import os
import json
import shutil
import urllib.request
import urllib.parse
from pathlib import Path

# Configuration
MUSIC_ROOT = Path(r"t:\Music")
Sonic Phoenix_DIR = MUSIC_ROOT / "sonic-phoenix"
SORTED_ROOT = MUSIC_ROOT / "Sorted"

IMAGE_EXTS = {'.jpg', '.jpeg', '.png', '.bmp', '.gif', '.tif', '.tiff'}

def fetch_itunes_art(artist, album):
    try:
        query = f"{artist} {album}"
        url = f"https://itunes.apple.com/search?term={urllib.parse.quote(query)}&entity=album&limit=1"
        with urllib.request.urlopen(url) as response:
            data = json.loads(response.read().decode())
            if data['resultCount'] > 0:
                art_url = data['results'][0]['artworkUrl100'].replace("100x100bb", "600x600bb")
                return art_url
    except: pass
    return None

def deep_art_sync():
    print("--- Final Deep Art Sync & HD Fetch Started ---")
    
    stats = {"local_migrated": 0, "fetched": 0}
    
    # 1. Build a map of all "Sorted" folders by their name (Artist and Album)
    # We map "Artist/Album" -> Absolute Path
    sorted_map = {}
    print("[1/3] Indexing Sorted Library...")
    for root, dirs, files in os.walk(SORTED_ROOT):
        path = Path(root)
        if path.parent == SORTED_ROOT: continue # Skip language roots
        if path.parent.parent == SORTED_ROOT: # This is likely an Artist folder
            pass
        if len(path.relative_to(SORTED_ROOT).parts) >= 3:
            # Structure: Lang/Artist/Album
            parts = path.relative_to(SORTED_ROOT).parts
            artist_album = f"{parts[1].lower()}/{parts[2].lower()}"
            sorted_map[artist_album] = path

    # 2. Crawl OLD folders for orphan art
    print("[2/3] Migrating Orphaned Art from Old Library...")
    skip_dirs = {"sonic-phoenix", "Sorted", ".agents", ".venv", "Duplicates_Staging", "ffmpeg"}
    
    for root, dirs, files in os.walk(MUSIC_ROOT):
        current_dir = Path(root)
        if any(skip in current_dir.parts for skip in skip_dirs):
            continue
            
        # Check if this folder has art
        images = [f for f in files if Path(f).suffix.lower() in IMAGE_EXTS]
        if not images: continue
        
        # Try to match this folder to a Sorted folder
        # Strategy: Best matching parts
        parts = current_dir.relative_to(MUSIC_ROOT).parts
        found_target = None
        
        if len(parts) >= 2:
            key = f"{parts[-2].lower()}/{parts[-1].lower()}"
            found_target = sorted_map.get(key)
        elif len(parts) == 1:
            # Just an artist folder? Move to any matching artist folder?
            # We'll stick to Artist/Album for safety unless specified
            pass
            
        if found_target:
            for img in images:
                src = current_dir / img
                dst = found_target / img
                if not dst.exists():
                    try:
                        shutil.copy2(src, dst)
                        stats["local_migrated"] += 1
                        print(f"[SYNC] {img} -> {found_target.name}")
                    except: pass

    # 3. Aggressive HD Fetching
    print("[3/3] Fetching Missing/High-Res Art from iTunes...")
    processed_albums = set()
    for root, dirs, files in os.walk(SORTED_ROOT):
        path = Path(root)
        parts = path.relative_to(SORTED_ROOT).parts
        if len(parts) == 3: # Lang/Artist/Album
            lang, artist, album = parts
            if artist.lower() == "unknown" or album.lower() == "unknown album": continue
            
            # Check if we already have a "good" cover
            existing_images = [f for f in files if Path(f).suffix.lower() in IMAGE_EXTS]
            has_good_cover = any(f.lower() in ["cover.jpg", "folder.jpg", "albumart.jpg"] for f in existing_images)
            
            if not has_good_cover:
                print(f"[SEARCH] Fetching HD cover: {artist} - {album}")
                art_url = fetch_itunes_art(artist, album)
                if art_url:
                    try:
                        dest_art = path / "cover.jpg"
                        urllib.request.urlretrieve(art_url, dest_art)
                        stats["fetched"] += 1
                        print(f"[HD] Saved official cover to {album}")
                    except: pass
                    
    # Final Cleanup
    print("\n[CLEANUP] Final pruning of empty folders...")
    cleanup_dirs(MUSIC_ROOT)
    
    print(f"\n--- Deep Art Sync Complete ---")
    print(f"Orphaned Art Recovered: {stats['local_migrated']}")
    print(f"High-Res Covers Fetched: {stats['fetched']}")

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
    deep_art_sync()
