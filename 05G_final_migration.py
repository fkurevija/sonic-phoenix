"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 5: Cleaning
Script Name : final_migration.py
Status      : HISTORICAL EVOLUTION
Description : Migrating all validated content to the permanent archive.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 3: Sorting & Organization
# Purpose: Final Migration Engine that moves remaining files and handles duplicates.

import os
import json
import shutil
import time
from pathlib import Path
from langdetect import detect, DetectorFactory
from mutagen import File as MutagenFile
from mutagen.id3 import ID3, TPE1, TIT2, TALB

# Ensure consistent language detection results
DetectorFactory.seed = 0

# Configuration
MUSIC_ROOT = Path(r"t:\Music")
DATA_DIR = MUSIC_ROOT / ".data"
Sonic Phoenix_DIR = MUSIC_ROOT / "sonic-phoenix"
CATALOG_FILE = DATA_DIR / "catalog.json"
RESULTS_FILE = DATA_DIR / "shazam_hash_results.json"
MAPPING_FILE = DATA_DIR / "movement_mapping.json"
SORTED_ROOT = MUSIC_ROOT / "Sorted"
DUPLICATES_DIR = Sonic Phoenix_DIR / "Duplicates_Staging"

# Language Mapping
LANG_MAP = {
    'en': 'English', 'hi': 'Hindi', 'te': 'Telugu', 'ta': 'Tamil',
    'pa': 'Punjabi', 'es': 'Spanish', 'fr': 'French', 'de': 'German',
    'id': 'Indonesian', 'tr': 'Turkish',
}

def detect_lang(text):
    try:
        code = detect(text)
        return LANG_MAP.get(code, code.upper())
    except:
        return "Unknown"

def sanitize_name(name, max_length=100):
    if not name: return "Unknown"
    if "," in name and len(name) > max_length:
        parts = [p.strip() for p in name.split(",")]
        if len(parts) > 1: name = f"{parts[0]} et al"
    for char in '<>:"/\\|?*':
        name = name.replace(char, "_")
    sanitized = name.strip()[:max_length].strip()
    return sanitized.rstrip('.')

def tag_file(path, artist, title, album="Unknown"):
    try:
        audio = MutagenFile(path)
        if audio is None: return
        if path.suffix.lower() == ".mp3":
            if not audio.tags: audio.add_tags()
            audio.tags.add(TPE1(encoding=3, text=artist))
            audio.tags.add(TIT2(encoding=3, text=title))
            audio.tags.add(TALB(encoding=3, text=album))
            audio.save()
    except: pass

def get_mapping():
    if MAPPING_FILE.exists():
        with open(MAPPING_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}

def save_mapping(mapping):
    with open(MAPPING_FILE, 'w', encoding='utf-8') as f:
        json.dump(mapping, f, indent=4)

def cleanup_empty_dirs(root_path):
    """Recursively deletes empty directories, avoiding internal project dirs."""
    skip_dirs = {"sonic-phoenix", "Sorted", ".agents", ".venv", "Duplicates_Staging", "ffmpeg"}
    for root, dirs, files in os.walk(root_path, topdown=False):
        current_dir = Path(root)
        if any(skip in current_dir.parts for skip in skip_dirs):
            continue
        if not os.listdir(root):
            try:
                os.rmdir(root)
                print(f"[CLEANUP] Deleted empty folder: {root}")
            except:
                pass

def organize_all(dry_run=False):
    if not CATALOG_FILE.exists() or not RESULTS_FILE.exists():
        return False

    with open(CATALOG_FILE, 'r', encoding='utf-8') as f:
        catalog = json.load(f)
    with open(RESULTS_FILE, 'r', encoding='utf-8') as f:
        shazam_results = json.load(f)
    
    mapping = get_mapping()
    hashes = catalog.get("hashes", {})
    stats = {"moved": 0, "duplicates": 0, "errors": 0}

    for h, paths in hashes.items():
        if not paths: continue
        
        result = shazam_results.get(h, {})
        # Even if not in results, we might want to move it as unidentified
        # but the catalog was our source of truth.
        
        primary_path = Path(paths[0])
        
        # Extension Fix Logic
        if not primary_path.exists():
            # Check if it's one of those extensionless _mp3 files
            if "_mp3" in primary_path.name and not primary_path.suffix:
                # We already have the path from catalog, but maybe it was moved or recorded without .mp3
                pass # The catalog should have the actual path on disk.

        if not primary_path.exists():
            continue

        # Determine target extension (handle _mp3 case)
        ext = primary_path.suffix
        if not ext and "_mp3" in primary_path.name:
            ext = ".mp3"
        elif not ext:
            ext = ".mp3" # Assume mp3 as per user request

        artist, title, album = "Unknown", primary_path.stem, "Unknown"
        is_identified = result.get("success", False)

        if is_identified:
            artist = sanitize_name(result.get("artist", "Unknown Artist"), 40)
            title = sanitize_name(result.get("title", f"Track_{h[:8]}"), 60)
            album = sanitize_name(result.get("album", "Unknown Album"), 40)
            lang = detect_lang(f"{artist} {title}")
            new_name = f"{artist} - {title}{ext}"
            target_base = SORTED_ROOT / lang / artist / album
        else:
            lang = detect_lang(primary_path.stem)
            new_name = f"{primary_path.stem}{ext}"
            try:
                rel_path = primary_path.relative_to(MUSIC_ROOT)
                target_base = SORTED_ROOT / "Unidentified" / lang / rel_path.parent
            except:
                target_base = SORTED_ROOT / "Unidentified" / lang
        
        target_path = target_base / new_name
        
        # Collision handling
        if target_path.exists():
            target_path = target_base / f"{target_path.stem} ({h[:8]}){ext}"

        if dry_run:
            print(f"[DRY] {primary_path.name} -> {target_path}")
        else:
            target_base.mkdir(parents=True, exist_ok=True)
            try:
                if is_identified:
                    tag_file(primary_path, result.get("artist"), result.get("title"), result.get("album"))
                
                shutil.move(str(primary_path), str(target_path))
                stats["moved"] += 1
                mapping[h] = {
                    "original_paths": paths,
                    "final_path": str(target_path),
                    "status": "Identified" if is_identified else "Unidentified",
                    "metadata": result if is_identified else None
                }
                print(f"[OK] Moved: {target_path.name}")
            except Exception as e:
                print(f"[ERROR] Failed to move {primary_path.name}: {e}")
                stats["errors"] += 1

        # Handle Duplicates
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

    if not dry_run:
        save_mapping(mapping)
        cleanup_empty_dirs(MUSIC_ROOT)
    
    return stats

if __name__ == "__main__":
    print("--- Final Migration Engine Started ---")
    stats = organize_all(dry_run=False) # Arming for final run
    print(f"\n--- Migration Complete ---")
    print(f"Total Moved: {stats['moved']}")
    print(f"Duplicates Staged: {stats['duplicates']}")
    print(f"Errors: {stats['errors']}")
    print(f"Mapping saved to: {MAPPING_FILE}")
