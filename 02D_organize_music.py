"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 2: Consolidation
Script Name : organize_music.py
Status      : HISTORICAL EVOLUTION
Description : The finalized script for initial hierarchical language/artist directory structure.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 3: Sorting & Organization
# Purpose: Master Organizer that moves identified files into the Sorted structure.

import os
import json
import shutil
import time
from pathlib import Path
from langdetect import detect, DetectorFactory
from mutagen import File as MutagenFile
from mutagen.id3 import ID3, TPE1, TIT2, TALB
from mutagen.flac import FLAC
from mutagen.mp4 import MP4

# Ensure consistent language detection results
DetectorFactory.seed = 0

# Configuration
MUSIC_ROOT = Path(r"t:\Music")
DATA_DIR = MUSIC_ROOT / ".data"
Sonic Phoenix_DIR = MUSIC_ROOT / "sonic-phoenix"
CATALOG_FILE = DATA_DIR / "catalog.json"
RESULTS_FILE = DATA_DIR / "shazam_hash_results.json"
SORTED_ROOT = MUSIC_ROOT / "Sorted"
DUPLICATES_DIR = Sonic Phoenix_DIR / "Duplicates_Staging"

# Language Mapping (ISO code -> Human Readable)
LANG_MAP = {
    'en': 'English',
    'hi': 'Hindi',
    'te': 'Telugu',
    'ta': 'Tamil',
    'pa': 'Punjabi',
    'es': 'Spanish',
    'fr': 'French',
    'de': 'German',
    'id': 'Indonesian',
    'tr': 'Turkish',
}

def detect_lang(text):
    try:
        code = detect(text)
        return LANG_MAP.get(code, code.upper())
    except:
        return "Unknown"

def sanitize_name(name, max_length=100):
    """Removes characters that are illegal in Windows filenames and truncates."""
    if not name: return "Unknown"
    
    # If it's a massive list of artists, take the first one and add "et al"
    if "," in name and len(name) > max_length:
        parts = [p.strip() for p in name.split(",")]
        if len(parts) > 1:
            name = f"{parts[0]} et al"

    for char in '<>:"/\\|?*':
        name = name.replace(char, "_")
    
    # Final truncation AND strip to remove any trailing spaces or periods created by the slice
    sanitized = name.strip()[:max_length].strip()
    
    # Windows doesn't like trailing periods either
    return sanitized.rstrip('.')

def tag_file(path, artist, title, album="Unknown"):
    """Universally updates tags for MP3, FLAC, M4A/MP4."""
    try:
        audio = MutagenFile(path)
        if audio is None: return # Format not supported
        
        # Handle MP3 (ID3)
        if hasattr(audio, 'add_tags'):
            try: audio.add_tags()
            except: pass
            
        if path.suffix.lower() == ".mp3":
            audio.tags.add(TPE1(encoding=3, text=artist))
            audio.tags.add(TIT2(encoding=3, text=title))
            audio.tags.add(TALB(encoding=3, text=album))
        elif path.suffix.lower() == ".flac":
            audio["artist"] = artist
            audio["title"] = title
            audio["album"] = album
        elif path.suffix.lower() in [".m4a", ".mp4"]:
            audio["\xa9ART"] = artist
            audio["\xa9nam"] = title
            audio["\xa9alb"] = album
        
        audio.save()
    except Exception as e:
        pass

def organize_once(dry_run=False):
    """Runs one pass of the organization logic."""
    if not CATALOG_FILE.exists() or not RESULTS_FILE.exists():
        return False

    try:
        with open(CATALOG_FILE, 'r', encoding='utf-8') as f:
            catalog = json.load(f)
        with open(RESULTS_FILE, 'r', encoding='utf-8') as f:
            shazam_results = json.load(f)
    except:
        # If file is busy or corrupted, skip this pass
        return False

    hashes = catalog.get("hashes", {})
    stats = {"identified": 0, "unidentified": 0, "pending": 0, "duplicates": 0, "failed": 0}

    for h, paths in hashes.items():
        if not paths: continue
        
        if h not in shazam_results:
            stats["pending"] += 1
            continue
            
        result = shazam_results.get(h, {})
        primary_path = Path(paths[0])
        if not primary_path.exists(): continue 

        # Defaults for variables used in collision check
        artist = "Unknown"
        title = primary_path.stem

        # 1. Determine Target Structure
        if result.get("success"):
            artist = sanitize_name(result.get("artist", "Unknown Artist"), max_length=40)
            title = sanitize_name(result.get("title", f"Track_{h[:8]}"), max_length=60)
            album = sanitize_name(result.get("album", "Unknown Album"), max_length=40)
            lang = detect_lang(f"{artist} {title}")
            new_filename = f"{artist} - {title}{primary_path.suffix}"
            target_path = SORTED_ROOT / lang / artist / album / new_filename
            stats["identified"] += 1
        else:
            # SHAZAM FAILED: Detect language from filename as a fallback
            lang = detect_lang(primary_path.stem)
            try:
                rel_path = primary_path.relative_to(MUSIC_ROOT)
                target_path = SORTED_ROOT / "Unidentified" / lang / rel_path
            except:
                target_path = SORTED_ROOT / "Unidentified" / lang / primary_path.name
            stats["unidentified"] += 1

        # 2. Perform the Move
        if dry_run:
            print(f"[DRY RUN] {primary_path.name} -> {target_path}", flush=True)
        else:
            # Tag only if identified
            if result.get("success"):
                tag_file(primary_path, result.get("artist", "Unknown"), result.get("title", primary_path.stem))
            
            # Collision Check: Don't overwrite existing files
            if target_path.exists():
                new_filename = f"{artist} - {title} ({h[:8]}){primary_path.suffix}"
                # If it's unidentified, we don't have artist/title vars so we use target path name
                if not result.get("success"):
                    target_path = target_path.parent / f"{target_path.stem} ({h[:8]}){target_path.suffix}"
                else:
                    target_path = target_path.parent / new_filename

            # Final Move
            target_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                shutil.move(str(primary_path), str(target_path))
                if not result.get("success"):
                    print(f"[OK UNKNOWN] {target_path.name}", flush=True)
                else:
                    print(f"[OK] {target_path.name}", flush=True)
            except Exception as e:
                stats["failed"] += 1

        # 3. Handle Duplicates
        if len(paths) > 1:
            for extra_path_str in paths[1:]:
                extra_path = Path(extra_path_str)
                if extra_path.exists():
                    dup_target = DUPLICATES_DIR / h[:8] / extra_path.name
                    if not dry_run:
                        dup_target.parent.mkdir(parents=True, exist_ok=True)
                        try: shutil.move(str(extra_path), str(dup_target))
                        except: pass
                    stats["duplicates"] += 1

    return stats

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Master Organizer")
    parser.add_argument("--watch", action="store_true", help="Run in a loop every 10 minutes")
    parser.add_argument("--dry", action="store_true", help="Run as dry run")
    args = parser.parse_args()

    while True:
        timestamp = time.strftime("%H:%M:%S")
        print(f"\n--- {timestamp} Organizer Wake-up ---", flush=True)
        
        res = organize_once(dry_run=args.dry)
        
        if res:
            print(f"Summary: {res['identified']} Identified, {res['unidentified']} Unidentified, {res['pending']} Pending Scan.", flush=True)
        else:
            print("Scanner hasn't produced any results yet (or file is busy). Waiting...", flush=True)
            
        if not args.watch:
            break
            
        print("\nSleeping for 10 minutes... (Ctrl+C to stop)", flush=True)
        time.sleep(600)
