"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 2: Consolidation
Script Name : organize_files.py
Status      : HISTORICAL EVOLUTION
Description : The early prototype for physically moving files into /Sorted/Lang/Artist directories.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 3: Sorting & Organization
# Purpose: File organizer that uses a final curated catalog for restructuring.

import os
import shutil
import json
import re
from pathlib import Path

# Paths
MUSIC_ROOT = Path(r"t:\Music")
DATA_DIR = MUSIC_ROOT / ".data"
Sonic Phoenix_DIR = MUSIC_ROOT / "sonic-phoenix"
STAGING_DIR = Sonic Phoenix_DIR / "Duplicates_Staging"
SORTED_DIR = MUSIC_ROOT / "Sorted"

CATALOG_FILE = DATA_DIR / "catalog.json"
FINAL_CATALOG_FILE = DATA_DIR / "final_catalog.json"

# Expanded map for short language codes returned by our NLP detector
LANGUAGE_MAP_EXPANDED = {
    'en': 'English', 'hi': 'Hindi', 'es': 'Spanish', 'ro': 'Romanian', 
    'fr': 'French', 'de': 'German', 'it': 'Italian', 'pt': 'Portuguese',
    'id': 'Indonesian', 'so': 'Somali', 'tl': 'Tagalog', 'sw': 'Swahili',
    'nl': 'Dutch', 'ca': 'Catalan', 'et': 'Estonian', 'fi': 'Finnish',
    'af': 'Afrikaans', 'sq': 'Albanian', 'da': 'Danish', 'tr': 'Turkish',
    'no': 'Norwegian', 'sv': 'Swedish', 'hr': 'Croatian', 'pl': 'Polish',
    'cy': 'Welsh', 'sl': 'Slovenian', 'hu': 'Hungarian', 'vi': 'Vietnamese',
    'lv': 'Latvian', 'cs': 'Czech', 'lt': 'Lithuanian', 'ru': 'Russian',
    'Unknown': 'Unknown'
}

def clean_name(name):
    """Removes illegal characters for Windows filenames/folders."""
    if not name:
        return "Unknown"
    # Remove chars: < > : " / \ | ? *
    name = re.sub(r'[<>:"/\\|?*]', '', str(name))
    return name.strip() or "Unknown"

def organize():
    if not STAGING_DIR.exists():
        STAGING_DIR.mkdir(parents=True)
    if not SORTED_DIR.exists():
        SORTED_DIR.mkdir(parents=True)

    print("Loading catalogs...")
    with open(CATALOG_FILE, 'r', encoding='utf-8') as f:
        hash_catalog = json.load(f)
    with open(FINAL_CATALOG_FILE, 'r', encoding='utf-8') as f:
        final_catalog = json.load(f)

    print("Step 1: Quarantining identical duplicates...")
    # We use the hash dictionary where key=hash, value=[list of file paths]
    hashes = hash_catalog.get("hashes", {})
    files_to_organize = set()
    duplicates_moved = 0
    
    for file_hash, file_paths in hashes.items():
        if not file_paths:
            continue
            
        # The first instance is our 'Primary' track to keep. The rest are exact dupes.
        primary_path = Path(file_paths[0])
        files_to_organize.add(str(primary_path))
        
        if len(file_paths) > 1:
            # We have duplicates!
            for dup_path_str in file_paths[1:]:
                dup_path = Path(dup_path_str)
                if dup_path.exists():
                    safe_name = f"{file_hash[:8]}_{dup_path.name}"
                    dest = STAGING_DIR / safe_name
                    shutil.move(str(dup_path), str(dest))
                    duplicates_moved += 1

    print(f"Moved {duplicates_moved} strict duplicates to {STAGING_DIR}")
    
    print("Step 2: Re-structuring the master library...")
    organized_count = 0
    errors = 0
    
    # Process only the 'Primary' files that we are keeping
    for file_path_str in files_to_organize:
        source_path = Path(file_path_str)
        
        # Make sure the file actually still exists before moving it
        if not source_path.exists():
            continue
            
        # Grab our curated metadata
        meta = final_catalog.get(file_path_str, {})
        raw_lang = meta.get("language", "Unknown").lower()
        
        # Standardize the language name
        language = LANGUAGE_MAP_EXPANDED.get(raw_lang, raw_lang.title())
        artist = clean_name(meta.get("artist", "Unknown Artist"))
        album = clean_name(meta.get("album", "Unknown Album"))
        title = clean_name(meta.get("title", source_path.stem))
        
        # Build the new destination: t:\Music\Sorted\Language\Artist\Album\Artist - Title.mp3
        target_dir = SORTED_DIR / language / artist / album
        target_dir.mkdir(parents=True, exist_ok=True)
        
        new_filename = f"{artist} - {title}{source_path.suffix}"
        dest_path = target_dir / new_filename
        
        # If a file surprisingly exists there already, add a counter
        counter = 1
        while dest_path.exists():
            new_filename = f"{artist} - {title} ({counter}){source_path.suffix}"
            dest_path = target_dir / new_filename
            counter += 1
            
        try:
            shutil.move(str(source_path), str(dest_path))
            organized_count += 1
        except Exception as e:
            print(f"Error moving {source_path.name}: {e}")
            errors += 1
            
    print(f"\nPhase 5 Complete!")
    print(f"Successfully sorted and renamed: {organized_count} files")
    if errors > 0:
        print(f"Failed to move: {errors} files (Check permissions or if files were in use)")
        
if __name__ == "__main__":
    organize()
