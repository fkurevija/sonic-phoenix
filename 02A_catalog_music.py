"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 2: Consolidation
Script Name : catalog_music.py
Status      : HISTORICAL EVOLUTION
Description : Built the core metadata JSON backbone separating 'English' and 'Hindi' using NLP (langdetect) classification.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 1: Cataloging & Metadata Extraction
# Purpose: Builds the initial map of the library by scanning files and calculating hashes.
#
# TECHNIQUES APPLIED:
# 1. SHA-256 Acoustic Hashing: Every audio file is fingerprinted using a full SHA-256 hash. 
#    This ensures "bit-perfect" deduplication, identifying identical audio content even if 
#    filenames or directory structures differ.
# 2. Recursive System Auditing: Scans the entire MUSIC_ROOT while explicitly protecting
#    system-critical folders (sonic-phoenix, .gemini, etc.) to ensure a clean data source.
# 3. Collision Staging: Identifies duplicate candidates and prepares them for the 
#    Duplicates_Staging quarantine process.

import os
import hashlib
import json
from pathlib import Path

# Setup directories
MUSIC_ROOT = Path(r"t:\Music")
DATA_DIR = MUSIC_ROOT / ".data"
Sonic Phoenix_DIR = MUSIC_ROOT / "sonic-phoenix"
STAGING_DIR = Sonic Phoenix_DIR / "Duplicates_Staging"
CATALOG_FILE = DATA_DIR / "catalog.json"

def get_file_hash(filepath, blocksize=65536):
    """Calculates the full SHA-256 hash of a file."""
    hasher = hashlib.sha256()
    try:
        with open(filepath, 'rb') as f:
            buf = f.read(blocksize)
            while len(buf) > 0:
                hasher.update(buf)
                buf = f.read(blocksize)
        return hasher.hexdigest()
    except Exception as e:
        print(f"Error reading {filepath}: {e}")
        return None

def catalog_files():
    print("Starting catalog process...")
    catalog = {"files": [], "hashes": {}}
    audio_extensions = {'.mp3', '.m4a', '.flac', '.wav', '.ogg', '.wma'}
    
    total_scanned = 0
    duplicate_candidates = 0

    for root, dirs, files in os.walk(MUSIC_ROOT):
        # Skip the Sonic Phoenix directory and any other tool directories
        if "sonic-phoenix" in root or ".gemini" in root:
            continue
            
        for file in files:
            path = Path(root) / file
            if path.suffix.lower() in audio_extensions:
                total_scanned += 1
                
                # Basic info
                file_info = {
                    "path": str(path),
                    "name": path.name,
                    "size": path.stat().st_size,
                    "suffix": path.suffix.lower()
                }
                
                # We can calculate full file hash to find basic 100% strict duplicates
                file_hash = get_file_hash(path)
                if file_hash:
                    file_info["hash"] = file_hash
                    if file_hash in catalog["hashes"]:
                        catalog["hashes"][file_hash].append(str(path))
                        duplicate_candidates += 1
                    else:
                        catalog["hashes"][file_hash] = [str(path)]
                
                catalog["files"].append(file_info)
                
                if total_scanned % 100 == 0:
                    print(f"Scanned {total_scanned} audio files...")

    # Save to catalog
    print(f"\nScan complete. Found {total_scanned} audio files.")
    print(f"Identified {duplicate_candidates} exact file duplicates based on hash.")
    
    with open(CATALOG_FILE, 'w', encoding='utf-8') as f:
        json.dump(catalog, f, indent=4)
    print(f"Catalog saved to {CATALOG_FILE}")

if __name__ == "__main__":
    if not Sonic Phoenix_DIR.exists():
        Sonic Phoenix_DIR.mkdir(parents=True)
    if not STAGING_DIR.exists():
        STAGING_DIR.mkdir(parents=True)
        
    catalog_files()
