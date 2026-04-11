"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 5: Cleaning
Script Name : force_delete_residue.py
Status      : HISTORICAL EVOLUTION
Description : Hard-purging Site-Branded MP3s (e.g. 'downloaded_from.com').

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 4: Cleanup & Finalization (Internal Phase 14)
# Purpose: Force-Deleting Residue and running the final project census.

import os
import shutil
import stat
from pathlib import Path

# Configuration
UNIDENTIFIED_ROOT = Path(r"t:\Music\Sorted\Unidentified")

def remove_readonly(func, path, excinfo):
    """Clear the read-only bit and retry the deletion."""
    os.chmod(path, stat.S_IWRITE)
    func(path)

def force_delete_unidentified():
    print("--- Phase 14: Force-Deleting Residue Started ---")
    
    if not UNIDENTIFIED_ROOT.exists():
        print("Scrub complete: Unidentified folder already gone.")
        return

    try:
        shutil.rmtree(UNIDENTIFIED_ROOT, onerror=remove_readonly)
        print(f"  Successfully deleted: {UNIDENTIFIED_ROOT}")
    except Exception as e:
        print(f"  [ERROR] Final scrub failed: {e}")

    # Final Census
    print("\n--- Final Project Census ---")
    song_count = 0
    lang_counts = {"English": 0, "Hindi": 0}

    for lang in ["English", "Hindi"]:
        lang_path = UNIDENTIFIED_ROOT.parent / lang
        if lang_path.exists():
            for root, dirs, files in os.walk(lang_path):
                for f in files:
                    if f.lower().endswith(('.mp3', '.flac', '.m4a')):
                        song_count += 1
                        lang_counts[lang] += 1
                        
    print(f"Total Unique Tracks: {song_count}")
    print(f"  English:           {lang_counts['English']}")
    print(f"  Hindi:             {lang_counts['Hindi']}")

if __name__ == "__main__":
    force_delete_unidentified()
