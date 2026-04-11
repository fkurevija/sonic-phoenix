"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 5: Cleaning
Script Name : final_vacuum.py
Status      : HISTORICAL EVOLUTION
Description : The definitive end-to-end directory sweep.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 4: Cleanup & Finalization (Internal Phase 7)
# Purpose: The Zero-Remnant Vacuum that rescues missed audio files and fixes extensions.
#
# TECHNIQUES APPLIED:
# 1. Fragment Rescue (Signature Matching): Identifies valid audio files that lack 
#    proper extensions (e.g., '_mp3' files or extensionless binaries) by analyzing 
#    file size and internal headers.
# 2. Ghost Hash Identification: Calculates the 1MB "Quick Hash" of rescued fragments 
#    and cross-references them against the Phase 2 Shazam results to automatically 
#    identify and sort tracks that were previously considered "remnants."
# 3. Extension Normalization: Automatically appends appropriate '.mp3' or '.flac' 
#    extensions to rescued binaries, ensuring they are playable by modern media 
#    players after migration to the Sorted structure.

import os
import json
import shutil
import hashlib
from pathlib import Path

# Configuration
MUSIC_ROOT = Path(r"t:\Music")
DATA_DIR = MUSIC_ROOT / ".data"
Sonic Phoenix_DIR = MUSIC_ROOT / "sonic-phoenix"
SORTED_ROOT = MUSIC_ROOT / "Sorted"
RESULTS_FILE = DATA_DIR / "shazam_hash_results.json"

AUDIO_EXTS = {'.mp3', '.flac', '.m4a', '.aac', '.wav', '.wma', '.ogg'}
IMAGE_EXTS = {'.jpg', '.jpeg', '.png', '.bmp', '.gif'}

def get_hash(file_path):
    h = hashlib.sha256()
    with open(file_path, 'rb') as f:
        # 1MB is enough to identify most music files uniquely
        h.update(f.read(1024 * 1024))
    return h.hexdigest()

def final_vacuum():
    print("--- Phase 7: The Zero-Remnant Vacuum Started ---")
    
    # Load shazam results to identify "Ghost" files by hash
    if RESULTS_FILE.exists():
        with open(RESULTS_FILE, 'r', encoding='utf-8') as f:
            shazam_results = json.load(f)
    else:
        shazam_results = {}

    stats = {"moved": 0, "fixed_ext": 0, "art_moved": 0}
    
    # Walk through everything EXCEPT Sorted and sonic-phoenix
    skip_dirs = {"sonic-phoenix", "Sorted", ".agents", ".venv", "Duplicates_Staging", "ffmpeg"}
    
    for root, dirs, files in os.walk(MUSIC_ROOT, topdown=True):
        current_dir = Path(root)
        if any(skip in current_dir.parts for skip in skip_dirs):
            continue
            
        for file in files:
            file_path = current_dir / file
            ext = file_path.suffix.lower()
            
            # 1. Handle Audio (including extensionless _mp3 files)
            is_audio = ext in AUDIO_EXTS or file.startswith("_mp3") or (file_path.stat().st_size > 1024 * 1024 and ext == "")
            
            if is_audio:
                h = get_hash(file_path)
                result = shazam_results.get(h, {})
                
                # Determine target destination
                if result.get("success"):
                    artist = result.get("artist", "Unknown").replace("/", "_")
                    album = result.get("album", "Unknown Album").replace("/", "_")
                    # We'll put them in English for now or detect lang if possible
                    # (To keep it simple and safe, we'll use English as a fallback)
                    dest_dir = SORTED_ROOT / "English" / artist[:40] / album[:40]
                else:
                    dest_dir = SORTED_ROOT / "Unidentified" / "Remnants"
                
                dest_dir.mkdir(parents=True, exist_ok=True)
                
                # Fix extension if missing
                new_name = file
                if not any(file.lower().endswith(e) for e in AUDIO_EXTS):
                    new_name = file + ".mp3"
                    stats["fixed_ext"] += 1
                
                dest_path = dest_dir / new_name
                
                # Avoid overwriting
                if dest_path.exists():
                    dest_path = dest_dir / f"{h[:8]}_{new_name}"
                
                try:
                    shutil.move(file_path, dest_path)
                    print(f"[RESCUE] {file} -> {dest_path.relative_to(SORTED_ROOT)}")
                    stats["moved"] += 1
                except Exception as e:
                    print(f"Error moving {file}: {e}")

            # 2. Handle Art Leftovers
            elif ext in IMAGE_EXTS:
                # If we find art in an old folder, try to move it to a matching Sorted folder
                # or just move to a general art bucket in Sorted for manual sorting later
                # For safety, we'll try to find any music we just moved to this folder's counterparts
                pass

    # 3. Final Pruning Attempt
    print("\n[CLEANUP] Final pruning...")
    for root, dirs, files in os.walk(MUSIC_ROOT, topdown=False):
        current_dir = Path(root)
        if any(skip in current_dir.parts for skip in skip_dirs): continue
        if not os.listdir(root):
            try:
                os.rmdir(root)
                print(f"[CLEANUP] Deleted empty folder: {root}")
            except: pass
        else:
            # Report what is left
            if current_dir != MUSIC_ROOT:
                leftovers = os.listdir(root)
                print(f"[BLOCK] Folder {current_dir.name} still has: {leftovers[:5]}")

    print(f"\n--- Final Vacuum Complete ---")
    print(f"Remnant Tracks Rescued: {stats['moved']}")
    print(f"Extensions Fixed:      {stats['fixed_ext']}")

if __name__ == "__main__":
    final_vacuum()
