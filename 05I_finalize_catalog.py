"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 5: Cleaning
Script Name : finalize_catalog.py
Status      : HISTORICAL EVOLUTION
Description : Locking the JSON stores to a read-only final state.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 4: Cleanup & Finalization
# Purpose: Finalizes the metadata catalog by merging ID3, Shazam, and Fallback data.

import os
import json
import shutil
from pathlib import Path
from langdetect import detect
from langdetect.lang_detect_exception import LangDetectException

# Configuration
MUSIC_ROOT = Path(r"t:\Music")
DATA_DIR = MUSIC_ROOT / ".data"
Sonic Phoenix_DIR = MUSIC_ROOT / "sonic-phoenix"
METADATA_FILE = DATA_DIR / "metadata_catalog.json"
SHAZAM_FILE = DATA_DIR / "shazam_results.json"
FINAL_CATALOG_FILE = DATA_DIR / "final_catalog.json"

# A basic map to make the language codes more readable
LANGUAGE_MAP = {
    'en': 'English',
    'hi': 'Hindi',
    'es': 'Spanish',
    'ro': 'Romanian',
    'fr': 'French',
    'de': 'German',
    'it': 'Italian',
    'pt': 'Portuguese',
    'ja': 'Japanese',
    'ko': 'Korean',
    'ta': 'Tamil',
    'te': 'Telugu',
    'mr': 'Marathi',
    'bn': 'Bengali',
    'ur': 'Urdu'
}

def detect_language(text_to_analyze):
    if not text_to_analyze or text_to_analyze.strip() == "":
        return 'Unknown'
    try:
        lang_code = detect(text_to_analyze)
        return LANGUAGE_MAP.get(lang_code, lang_code.upper())
    except LangDetectException:
        # Happens if text is pure numbers/symbols or too short
        return 'Unknown'

def finalize_catalog():
    print("Loading data...")
    if not METADATA_FILE.exists():
        print("Missing metadata_catalog.json. Please run extract_metadata.py first.")
        return
        
    with open(METADATA_FILE, 'r', encoding='utf-8') as f:
        meta_catalog = json.load(f)
        
    shazam_data = {}
    if SHAZAM_FILE.exists():
        with open(SHAZAM_FILE, 'r', encoding='utf-8') as f:
            shazam_data = json.load(f)
            
    final_catalog = {}
    
    # 1. Process files that had clean ID3 tags natively
    print("Processing properly tagged files...")
    for entry in meta_catalog.get("tagged_files", []):
        path = entry["path"]
        artist = entry["metadata"].get("artist") or "Unknown Artist"
        title = entry["metadata"].get("title") or "Unknown Title"
        album = entry["metadata"].get("album") or "Unknown Album"
        
        # Analyze Language
        text_for_nlp = f"{artist} {title} {album}"
        lang = detect_language(text_for_nlp)
        
        final_catalog[path] = {
            "artist": artist,
            "title": title,
            "album": album,
            "language": lang,
            "source": "ID3"
        }

    # 2. Process untagged files by checking if Shazam rescued them
    print("Processing untagged files against Shazam results...")
    for entry in meta_catalog.get("untagged_files", []):
        path = entry["path"]
        
        if path in shazam_data and shazam_data[path].get("title"):
            match = shazam_data[path]
            artist = match.get("artist") or "Unknown Artist"
            title = match.get("title") or "Unknown Title"
            
            text_for_nlp = f"{artist} {title}"
            lang = detect_language(text_for_nlp)
            
            final_catalog[path] = {
                "artist": artist,
                "title": title,
                "album": "Unknown Album",
                "language": lang,
                "source": "Shazam"
            }
        else:
            # If shazam failed too, keep original partial data or mark unknown
            meta = entry["metadata"]
            artist = meta.get("artist") or "Unknown Artist"
            title = meta.get("title") or Path(path).stem  # Default to filename if fully empty
            
            text_for_nlp = f"{artist} {title}"
            lang = detect_language(text_for_nlp)
            
            final_catalog[path] = {
                "artist": artist,
                "title": title,
                "album": "Unknown Album",
                "language": lang,
                "source": "Filename_Fallback"
            }
            
    # Save the master catalog
    with open(FINAL_CATALOG_FILE, 'w', encoding='utf-8') as f:
        json.dump(final_catalog, f, indent=4)
        
    print(f"\nSuccessfully generated Final Catalog!")
    print(f"Total Tracks Processed: {len(final_catalog)}")
    
    # Print a quick language distribution summary
    lang_counts = {}
    for data in final_catalog.values():
        l = data["language"]
        lang_counts[l] = lang_counts.get(l, 0) + 1
        
    print("\nLanguage Distribution:")
    for l, count in sorted(lang_counts.items(), key=lambda x: x[1], reverse=True):
        print(f" - {l}: {count} tracks")

if __name__ == "__main__":
    finalize_catalog()
